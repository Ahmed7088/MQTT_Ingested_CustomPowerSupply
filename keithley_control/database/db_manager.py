"""Database manager for storing power supply data."""

import time
import sqlite3
import os
import json
from typing import Dict, List, Any, Tuple, Optional
import pandas as pd
import requests

class DatabaseManager:
    """Database manager for storing and retrieving power supply data."""
    
    def __init__(self, local_db_path: str = "keithley_data.db", remote_enabled: bool = False):
        """Initialize the database manager.
        
        Args:
            local_db_path: Path to the local SQLite database file
            remote_enabled: Whether to enable remote database connection for Grafana
        """
        self.local_db_path = local_db_path
        self.remote_enabled = remote_enabled
        self.remote_config = self._load_remote_config()
        self._init_local_db()
    
    def _load_remote_config(self) -> Dict[str, Any]:
        """Load remote database configuration from config file."""
        config_path = os.path.join(os.path.dirname(__file__), "remote_config.json")
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading remote config: {e}")
        
        # Default configuration
        return {
            "enabled": False,
            "server_url": "http://localhost:8086",  # Default InfluxDB URL
            "database": "keithley_data",
            "username": "",
            "password": "",
            "measurement": "power_supply_readings"
        }
    
    def save_remote_config(self, config: Dict[str, Any]) -> None:
        """Save remote database configuration to config file."""
        config_path = os.path.join(os.path.dirname(__file__), "remote_config.json")
        try:
            with open(config_path, 'w') as f:
                json.dump(config, f, indent=4)
            self.remote_config = config
            self.remote_enabled = config.get("enabled", False)
        except Exception as e:
            print(f"Error saving remote config: {e}")
    
    def _init_local_db(self) -> None:
        """Initialize the local SQLite database."""
        try:
            conn = sqlite3.connect(self.local_db_path)
            cursor = conn.cursor()
            
            # Create tables if they don't exist
            cursor.execute('''
            CREATE TABLE IF NOT EXISTS instruments (
                id INTEGER PRIMARY KEY,
                name TEXT UNIQUE,
                model TEXT,
                serial_number TEXT
            )
            ''')
            
            cursor.execute('''
            CREATE TABLE IF NOT EXISTS readings (
                id INTEGER PRIMARY KEY,
                timestamp REAL,
                instrument_id INTEGER,
                channel INTEGER,
                voltage REAL,
                current REAL,
                FOREIGN KEY (instrument_id) REFERENCES instruments (id)
            )
            ''')
            
            conn.commit()
            conn.close()
        except Exception as e:
            print(f"Error initializing local database: {e}")
    
    def register_instrument(self, name: str, model: str = "", serial_number: str = "") -> int:
        """Register an instrument in the database.
        
        Args:
            name: Instrument name
            model: Instrument model
            serial_number: Instrument serial number
            
        Returns:
            Instrument ID
        """
        try:
            conn = sqlite3.connect(self.local_db_path)
            cursor = conn.cursor()
            
            # Check if instrument already exists
            cursor.execute("SELECT id FROM instruments WHERE name = ?", (name,))
            result = cursor.fetchone()
            
            if result:
                return result[0]
            
            # Insert new instrument
            cursor.execute(
                "INSERT INTO instruments (name, model, serial_number) VALUES (?, ?, ?)",
                (name, model, serial_number)
            )
            instrument_id = cursor.lastrowid
            conn.commit()
            conn.close()
            return instrument_id
        except Exception as e:
            print(f"Error registering instrument: {e}")
            return -1
    
    def add_reading(self, instrument_name: str, timestamp: float, channel: int, 
                   voltage: float, current: float) -> bool:
        """Add a reading to the database.
        
        Args:
            instrument_name: Name of the instrument
            timestamp: Timestamp of the reading
            channel: Channel number
            voltage: Voltage reading
            current: Current reading
            
        Returns:
            Success status
        """
        try:
            # Add to local database
            conn = sqlite3.connect(self.local_db_path)
            cursor = conn.cursor()
            
            # Get instrument ID
            cursor.execute("SELECT id FROM instruments WHERE name = ?", (instrument_name,))
            result = cursor.fetchone()
            
            if not result:
                # Register instrument if not found
                instrument_id = self.register_instrument(instrument_name)
            else:
                instrument_id = result[0]
            
            # Insert reading
            cursor.execute(
                "INSERT INTO readings (timestamp, instrument_id, channel, voltage, current) VALUES (?, ?, ?, ?, ?)",
                (timestamp, instrument_id, channel, voltage, current)
            )
            
            conn.commit()
            conn.close()
            
            # Add to remote database if enabled
            if self.remote_enabled and self.remote_config.get("enabled", False):
                self._send_to_remote(instrument_name, timestamp, channel, voltage, current)
            
            return True
        except Exception as e:
            print(f"Error adding reading: {e}")
            return False
    
    def _send_to_remote(self, instrument_name: str, timestamp: float, channel: int,
                       voltage: float, current: float) -> bool:
        """Send reading to remote database (InfluxDB for Grafana).
        
        Args:
            instrument_name: Name of the instrument
            timestamp: Timestamp of the reading
            channel: Channel number
            voltage: Voltage reading
            current: Current reading
            
        Returns:
            Success status
        """
        try:
            config = self.remote_config
            url = f"{config['server_url']}/write?db={config['database']}"
            
            # Format data in InfluxDB line protocol
            timestamp_ns = int(timestamp * 1_000_000_000)  # Convert to nanoseconds
            data = f"{config['measurement']},instrument={instrument_name},channel={channel} "
            data += f"voltage={voltage},current={current} {timestamp_ns}"
            
            # Authentication headers if provided
            headers = {}
            auth = None
            if config.get('username') and config.get('password'):
                auth = (config['username'], config['password'])
            
            # Send data
            response = requests.post(url, data=data, headers=headers, auth=auth)
            
            if response.status_code < 200 or response.status_code >= 300:
                print(f"Error sending to remote database: {response.text}")
                return False
            
            return True
        except Exception as e:
            print(f"Error sending to remote database: {e}")
            return False
    
    def get_readings(self, instrument_name: Optional[str] = None, 
                   start_time: Optional[float] = None,
                   end_time: Optional[float] = None,
                   channel: Optional[int] = None) -> List[Tuple]:
        """Get readings from the database.
        
        Args:
            instrument_name: Optional filter by instrument name
            start_time: Optional filter by start time
            end_time: Optional filter by end time
            channel: Optional filter by channel
            
        Returns:
            List of readings (timestamp, instrument_name, channel, voltage, current)
        """
        try:
            conn = sqlite3.connect(self.local_db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            query = """
            SELECT r.timestamp, i.name as instrument_name, r.channel, r.voltage, r.current
            FROM readings r
            JOIN instruments i ON r.instrument_id = i.id
            WHERE 1=1
            """
            params = []
            
            if instrument_name:
                query += " AND i.name = ?"
                params.append(instrument_name)
            
            if start_time:
                query += " AND r.timestamp >= ?"
                params.append(start_time)
            
            if end_time:
                query += " AND r.timestamp <= ?"
                params.append(end_time)
            
            if channel:
                query += " AND r.channel = ?"
                params.append(channel)
            
            query += " ORDER BY r.timestamp ASC"
            
            cursor.execute(query, params)
            results = [dict(row) for row in cursor.fetchall()]
            
            conn.close()
            return results
        except Exception as e:
            print(f"Error getting readings: {e}")
            return []
    
    def export_to_csv(self, filepath: str, instrument_name: Optional[str] = None,
                     start_time: Optional[float] = None,
                     end_time: Optional[float] = None) -> bool:
        """Export readings to CSV file.
        
        Args:
            filepath: Path to CSV file
            instrument_name: Optional filter by instrument name
            start_time: Optional filter by start time
            end_time: Optional filter by end time
            
        Returns:
            Success status
        """
        try:
            readings = self.get_readings(instrument_name, start_time, end_time)
            
            if not readings:
                print("No readings to export")
                return False
            
            df = pd.DataFrame(readings)
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s')
            df.to_csv(filepath, index=False)
            
            return True
        except Exception as e:
            print(f"Error exporting to CSV: {e}")
            return False

# Create a global instance for easy import
db_manager = DatabaseManager()
