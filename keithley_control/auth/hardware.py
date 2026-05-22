import os
import subprocess
import hashlib
import uuid
import platform

def get_mac_address() -> str:
    """Get the MAC address of the device."""
    mac = uuid.getnode()
    return ':'.join(('%012X' % mac)[i:i+2] for i in range(0, 12, 2))

def get_motherboard_uuid() -> str:
    """Get Motherboard UUID (Windows only fallback to node)."""
    if platform.system() == 'Windows':
        try:
            output = subprocess.check_output(
                'wmic csproduct get uuid', 
                shell=True, 
                stderr=subprocess.STDOUT
            ).decode('utf-8')
            lines = output.strip().split('\n')
            if len(lines) >= 2:
                return lines[1].strip()
        except Exception:
            pass
    return str(uuid.getnode())

def generate_device_id() -> str:
    """
    Generate a unique device ID by hashing MAC address and Motherboard UUID.
    This creates a consistent, unique identifier for the machine to prevent sharing.
    """
    mac = get_mac_address()
    mb_uuid = get_motherboard_uuid()
    
    unique_string = f"{mac}-{mb_uuid}"
    return hashlib.sha256(unique_string.encode('utf-8')).hexdigest()

if __name__ == "__main__":
    print(f"Device ID: {generate_device_id()}")
