#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

def calculate_file_hash(file_path):
    """Calculate SHA-256 hash of a file."""
    sha256_hash = hashlib.sha256()
    with open(file_path, "rb") as f:
        for byte_block in iter(lambda: f.read(4096), b""):
            sha256_hash.update(byte_block)
    return sha256_hash.hexdigest()

def verify_files(install_dir, checksums_file):
    """Verify all files against their checksums."""
    with open(checksums_file, 'r') as f:
        checksums = json.load(f)
    
    corrupted_files = []
    missing_files = []
    
    for file_path, expected_hash in checksums.items():
        full_path = os.path.join(install_dir, file_path)
        if not os.path.exists(full_path):
            missing_files.append(file_path)
        else:
            current_hash = calculate_file_hash(full_path)
            if current_hash != expected_hash:
                corrupted_files.append(file_path)
    
    return corrupted_files, missing_files

def repair_file(file_path, backup_dir):
    """Attempt to repair a file from backup."""
    try:
        backup_path = os.path.join(backup_dir, os.path.basename(file_path))
        if os.path.exists(backup_path):
            shutil.copy2(backup_path, file_path)
            return True
        return False
    except Exception as e:
        print(f"Error repairing {file_path}: {e}", file=sys.stderr)
        return False

def generate_checksums(install_dir, output_file):
    """Generate checksums for all files in the installation directory."""
    checksums = {}
    install_path = Path(install_dir)
    
    for file_path in install_path.rglob('*'):
        if file_path.is_file():
            relative_path = str(file_path.relative_to(install_path))
            checksums[relative_path] = calculate_file_hash(str(file_path))
    
    with open(output_file, 'w') as f:
        json.dump(checksums, f, indent=2)
    
    return True

def main():
    parser = argparse.ArgumentParser(description='Keithley Control Software Repair Tool')
    parser.add_argument('--check', help='Check installation directory for corrupted files')
    parser.add_argument('--repair', help='Repair corrupted files in installation directory')
    parser.add_argument('--generate', help='Generate checksums for installation directory')
    parser.add_argument('--checksums', help='Path to checksums file', required=True)
    parser.add_argument('--backup-dir', help='Path to backup directory', default=None)
    parser.add_argument('--save', help='Path to save generated checksums')
    
    args = parser.parse_args()
    
    if args.generate:
        if not args.save:
            print("Error: --save is required with --generate", file=sys.stderr)
            return 1
        
        success = generate_checksums(args.generate, args.save)
        return 0 if success else 1
    
    if args.check:
        corrupted, missing = verify_files(args.check, args.checksums)
        if corrupted or missing:
            print("Installation is corrupted:", file=sys.stderr)
            for f in corrupted:
                print(f"  Corrupted: {f}", file=sys.stderr)
            for f in missing:
                print(f"  Missing: {f}", file=sys.stderr)
            return 1
        print("Installation is intact")
        return 0
    
    if args.repair:
        if not args.backup_dir:
            print("Error: --backup-dir is required for repair", file=sys.stderr)
            return 1
        
        corrupted, missing = verify_files(args.repair, args.checksums)
        success = True
        
        for file_path in corrupted + missing:
            full_path = os.path.join(args.repair, file_path)
            if not repair_file(full_path, args.backup_dir):
                print(f"Failed to repair: {file_path}", file=sys.stderr)
                success = False
        
        return 0 if success else 1
    
    parser.print_help()
    return 1

if __name__ == '__main__':
    sys.exit(main())
