import os
import json
import hashlib
from datetime import datetime
import base64
from cryptography.fernet import Fernet
from .hardware import generate_device_id

# Optional drivers depending on user's EC2 Database choice
try:
    import pymysql
except ImportError:
    pymysql = None

try:
    import psycopg2
except ImportError:
    psycopg2 = None

class AuthError(Exception):
    pass

class DatabaseAuthenticator:
    def __init__(self, config_file: str = "db_config.json"):
        self.config_file = config_file
        self.db_type = None
        self.host = None
        self.port = None
        self.user = None
        self.password = None
        self.database = None
        # Legacy file (pre-unified). We now store local admin hash inside the main encrypted config.
        self.local_config_file = "local_admin_config.json"
        self._config_error = None
        self._init_local_admin()
        self._load_config()

    def _init_local_admin(self):
        """Initialize local admin configuration if it doesn't exist."""
        # Ensure local admin hash exists in unified config (stored in db_config.json).
        unified = self._load_unified_config(allow_create=True)
        if unified.get("local_admin_hash"):
            return

        # Migration path: if legacy local_admin_config.json exists and can be decrypted, move its hash.
        legacy = self._load_local_admin_config()
        legacy_hash = legacy.get("local_admin_hash") if isinstance(legacy, dict) else None

        # Default local password should be configured before production use
        default_hash = hashlib.sha256("change-me-before-production".encode('utf-8')).hexdigest()
        unified["local_admin_hash"] = legacy_hash or default_hash
        self._save_unified_config(unified)

    def _load_local_admin_config(self) -> dict:
        """Load and decrypt the local admin configuration."""
        if not os.path.exists(self.local_config_file):
            return {}
        try:
            with open(self.local_config_file, 'rb') as f:
                encrypted_data = f.read()
            fernet = Fernet(self._get_encryption_key())
            decrypted_data = fernet.decrypt(encrypted_data)
            return json.loads(decrypted_data.decode('utf-8'))
        except Exception:
            return {}

    def _save_local_admin_config(self, config: dict):
        """Encrypt and save the local admin configuration."""
        fernet = Fernet(self._get_encryption_key())
        config["last_updated"] = datetime.now().isoformat()
        config_data = json.dumps(config, indent=4).encode('utf-8')
        encrypted_data = fernet.encrypt(config_data)
        with open(self.local_config_file, 'wb') as f:
            f.write(encrypted_data)

    def authenticate_local_admin(self, password: str) -> dict:
        """Verify the local admin password."""
        config = self._load_unified_config(allow_create=True)
        stored_hash = config.get("local_admin_hash")
        if not stored_hash:
            return {"success": False, "message": "Local admin configuration missing."}
        
        if self.verify_password(stored_hash, password):
            return {"success": True, "message": "Local authentication successful.", "is_admin": True}
        return {"success": False, "message": "Invalid local admin password."}

    def update_local_admin_password(self, new_password: str) -> bool:
        """Update the local admin password securely."""
        new_hash = hashlib.sha256(new_password.encode('utf-8')).hexdigest()
        unified = self._load_unified_config(allow_create=True)
        unified["local_admin_hash"] = new_hash
        self._save_unified_config(unified)
        return True

    def _load_unified_config(self, allow_create: bool = False) -> dict:
        """
        Unified encrypted config stored in self.config_file (db_config.json by default).
        Contains:
          - db fields (db_type/host/port/user/password/database)
          - local_admin_hash
        """
        if not os.path.exists(self.config_file):
            if allow_create:
                self._create_default_config()
                # After create, fall through to load
            else:
                return {}

        try:
            with open(self.config_file, "rb") as f:
                raw_data = f.read()
            config = None
            try:
                # Migration: plain JSON
                config = json.loads(raw_data.decode("utf-8"))
                self._save_encrypted_config(config)
            except (json.JSONDecodeError, UnicodeDecodeError):
                fernet = Fernet(self._get_encryption_key())
                decrypted_data = fernet.decrypt(raw_data)
                config = json.loads(decrypted_data.decode("utf-8"))
            return config if isinstance(config, dict) else {}
        except Exception:
            return {}

    def _save_unified_config(self, config: dict) -> None:
        try:
            self._save_encrypted_config(config)
        except Exception:
            pass

    def _get_encryption_key(self) -> bytes:
        """Derive a 32-byte Fernet key from the hardware device ID."""
        device_id = generate_device_id()
        # Fernet keys must be 32 url-safe base64-encoded bytes.
        # We take the SHA256 of the device_id (already a hex string) and encode it.
        key_bytes = hashlib.sha256(device_id.encode()).digest()
        return base64.urlsafe_b64encode(key_bytes)

    def _load_config(self):
        """Load database credentials from config file. Handles both plain and encrypted formats."""
        if not os.path.exists(self.config_file):
            self._create_default_config()
            self._config_error = (
                f"Database configuration file not found. A default {self.config_file} was created. "
                "Please fill it with EC2 DB credentials."
            )
            return

        try:
            config = self._load_unified_config(allow_create=False)
            if config:
                self.db_type = config.get("db_type", "mysql").lower()
                self.host = config.get("host", "")
                self.port = config.get("port", 3306)
                self.user = config.get("user", "")
                self.password = config.get("password", "")
                self.database = config.get("database", "")
        except Exception as e:
            # Keep authenticator alive so local admin can still log in.
            self._config_error = f"Failed to load or decrypt config: {e}"
            self.db_type = None
            self.host = None
            self.port = None
            self.user = None
            self.password = None
            self.database = None

    def _save_encrypted_config(self, config: dict):
        """Encrypt and save the database configuration."""
        fernet = Fernet(self._get_encryption_key())
        config_data = json.dumps(config, indent=4).encode('utf-8')
        encrypted_data = fernet.encrypt(config_data)
        with open(self.config_file, 'wb') as f:
            f.write(encrypted_data)

    def _create_default_config(self):
        default_config = {
            "db_type": "mysql",  # or postgresql
            "host": "your-ec2-ip-or-dns",
            "port": 3306,
            "user": "root",
            "password": "",
            "database": "keithley_auth",
            # Stored here as well, so we only need one encrypted config file.
            "local_admin_hash": hashlib.sha256("change-me-before-production".encode('utf-8')).hexdigest(),
        }
        self._save_encrypted_config(default_config)

    def update_config(self, db_type, host, port, user, password, database):
        """Public method to update and securely save the database configuration."""
        new_config = {
            "db_type": db_type,
            "host": host,
            "port": int(port),
            "user": user,
            "password": password,
            "database": database
        }
        self._save_encrypted_config(new_config)
        # Refresh instance variables
        self.db_type = db_type.lower()
        self.host = host
        self.port = int(port)
        self.user = user
        self.password = password
        self.database = database

    def _get_connection(self):
        """Establish direct connection to the database."""
        if self._config_error:
            raise AuthError(self._config_error)
        if self.db_type == "mysql":
            if pymysql is None:
                raise AuthError("pymysql is not installed. Please install it to connect to MySQL/MariaDB.")
            return pymysql.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
                cursorclass=pymysql.cursors.DictCursor
            )
        elif self.db_type in ["postgresql", "postgres"]:
            if psycopg2 is None:
                raise AuthError("psycopg2 is not installed. Please install it to connect to PostgreSQL.")
            return psycopg2.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                password=self.password,
                database=self.database,
            )
        else:
            raise AuthError(f"Unsupported database type: {self.db_type}")

    def verify_password(self, stored_hash: str, provided_password: str) -> bool:
        """Verify password. Assumes SHA256 hashing for simplicity, or adapt to bcrypt if required."""
        hash_pass = hashlib.sha256(provided_password.encode('utf-8')).hexdigest()
        return stored_hash == hash_pass

    def authenticate_user(self, username: str, password: str, device_id: str) -> dict:
        """
        Authenticate user, verify hardware lock and subscription status.
        Returns a dictionary with status and message.
        """
        conn = None
        try:
            conn = self._get_connection()
            
            if self.db_type == "mysql":
                cursor = conn.cursor()
                # We check for is_admin if it exists, otherwise fall back to username 'admin'
                query = "SELECT id, password_hash, device_id, subscription_end_date, is_active, is_admin FROM users WHERE username = %s"
                try:
                    cursor.execute(query, (username,))
                except Exception:
                    # Fallback if is_admin column doesn't exist yet
                    query = "SELECT id, password_hash, device_id, subscription_end_date, is_active FROM users WHERE username = %s"
                    cursor.execute(query, (username,))
                user_record = cursor.fetchone()
            else: # postgresql
                import psycopg2.extras
                cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
                query = "SELECT id, password_hash, device_id, subscription_end_date, is_active, is_admin FROM users WHERE username = %s"
                try:
                    cursor.execute(query, (username,))
                except Exception:
                    # Fallback if is_admin column doesn't exist yet
                    query = "SELECT id, password_hash, device_id, subscription_end_date, is_active FROM users WHERE username = %s"
                    cursor.execute(query, (username,))
                user_record = cursor.fetchone()

            if not user_record:
                return {"success": False, "message": "Invalid username or password."}
            
            # Convert to dict if postgres
            if type(user_record) is not dict:
                user_record = dict(user_record)

            if not user_record.get('is_active', False):
                return {"success": False, "message": "Account is inactive."}

            if not self.verify_password(user_record['password_hash'], password):
                return {"success": False, "message": "Invalid username or password."}

            # Hardware Locking Check (Single user per application)
            is_admin = user_record.get('is_admin', False) or username.lower() == 'admin'
            
            if not is_admin:
                stored_device_id = user_record.get('device_id')
                if stored_device_id and stored_device_id != device_id:
                    return {"success": False, "message": "Hardware lock failed. This account is registered to another device."}
                elif not stored_device_id:
                    # If no device ID is registered yet, bind this device to the account
                    update_query = "UPDATE users SET device_id = %s WHERE id = %s"
                    cursor.execute(update_query, (device_id, user_record['id']))
                    conn.commit()

            # Subscription Check
            sub_end = user_record.get('subscription_end_date')
            if not sub_end:
                 return {"success": False, "message": "No active subscription found."}
            
            if isinstance(sub_end, str):
                try:
                    sub_end = datetime.fromisoformat(sub_end.replace('Z', '+00:00'))
                except ValueError:
                    # simplistic fallback for YYYY-MM-DD
                    sub_end = datetime.strptime(sub_end.split(' ')[0], "%Y-%m-%d")
                    
            if datetime.now() > sub_end:
                return {"success": False, "message": "Subscription has expired."}

            return {"success": True, "message": "Login successful. Subscription valid.", "is_admin": is_admin}

        except AuthError as ae:
            return {"success": False, "message": str(ae)}
        except Exception as e:
            return {"success": False, "message": f"Database Error: {str(e)}"}
        finally:
            if conn:
                conn.close()

    def get_all_users(self) -> list:
        """Fetch all users from the database."""
        conn = None
        try:
            conn = self._get_connection()
            if self.db_type == "mysql":
                cursor = conn.cursor()
            else:
                import psycopg2.extras
                cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
            
            # Try to fetch is_admin, fallback if not exists
            try:
                cursor.execute("SELECT id, username, device_id, subscription_end_date, is_active, is_admin FROM users")
            except Exception:
                cursor.execute("SELECT id, username, device_id, subscription_end_date, is_active FROM users")
            
            users = cursor.fetchall()
            return [dict(u) if not isinstance(u, dict) else u for u in users]
        finally:
            if conn:
                conn.close()

    def create_user(self, username, password, sub_end_date, is_admin=False) -> bool:
        """Create a new user."""
        conn = None
        password_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            # Check if is_admin column exists
            try:
                query = "INSERT INTO users (username, password_hash, subscription_end_date, is_admin) VALUES (%s, %s, %s, %s)"
                cursor.execute(query, (username, password_hash, sub_end_date, is_admin))
            except Exception:
                # Fallback
                query = "INSERT INTO users (username, password_hash, subscription_end_date) VALUES (%s, %s, %s)"
                cursor.execute(query, (username, password_hash, sub_end_date))
                
            conn.commit()
            return True
        finally:
            if conn:
                conn.close()

    def update_user(self, user_id, username=None, password=None, sub_end_date=None, is_active=None, is_admin=None) -> bool:
        """Update an existing user's information."""
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            
            updates = []
            params = []
            
            if username:
                updates.append("username = %s")
                params.append(username)
            if password:
                password_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
                updates.append("password_hash = %s")
                params.append(password_hash)
            if sub_end_date:
                updates.append("subscription_end_date = %s")
                params.append(sub_end_date)
            if is_active is not None:
                updates.append("is_active = %s")
                params.append(is_active)
            if is_admin is not None:
                try:
                    updates.append("is_admin = %s")
                    params.append(is_admin)
                except Exception:
                    pass # ignore if column doesn't exist
            
            if not updates:
                return False
                
            query = f"UPDATE users SET {', '.join(updates)} WHERE id = %s"
            params.append(user_id)
            cursor.execute(query, tuple(params))
            conn.commit()
            return True
        finally:
            if conn:
                conn.close()

    def delete_user(self, user_id) -> bool:
        """Delete a user."""
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM users WHERE id = %s", (user_id,))
            conn.commit()
            return True
        finally:
            if conn:
                conn.close()

    def clear_hardware_lock(self, user_id) -> bool:
        """Reset the device_id for a user, allowing them to log in from a new device."""
        conn = None
        try:
            conn = self._get_connection()
            cursor = conn.cursor()
            cursor.execute("UPDATE users SET device_id = NULL WHERE id = %s", (user_id,))
            conn.commit()
            return True
        finally:
            if conn:
                conn.close()

    def generate_schema_sql(self) -> str:
        """Returns the SQL needed to create the users table on the EC2 DB."""
        return """
        CREATE TABLE users (
            id SERIAL PRIMARY KEY, -- Use AUTO_INCREMENT for MySQL instead of SERIAL
            username VARCHAR(50) UNIQUE NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            device_id VARCHAR(255),
            subscription_end_date TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE,
            is_admin BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        -- Note: Insert passwords hashed using SHA256
        """

