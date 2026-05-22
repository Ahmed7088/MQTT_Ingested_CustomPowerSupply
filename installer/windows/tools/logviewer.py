#!/usr/bin/env python3
import sys
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
from datetime import datetime
import os
import re

class LogViewer(tk.Tk):
    def __init__(self):
        super().__init__()

        self.title("Keithley Control - Installation Log Viewer")
        self.geometry("800x600")
        
        # Set theme and style
        style = ttk.Style()
        style.theme_use('clam')  # or 'vista' on Windows
        
        # Configure colors
        style.configure("Toolbar.TFrame", background='#f0f0f0')
        style.configure("Status.TLabel", background='#f0f0f0')
        
        self.create_widgets()
        self.load_log()
        
        # Auto-refresh every 5 seconds
        self.after(5000, self.refresh_log)

    def create_widgets(self):
        # Toolbar
        toolbar = ttk.Frame(self, style="Toolbar.TFrame")
        toolbar.pack(fill=tk.X, padx=5, pady=5)
        
        ttk.Button(toolbar, text="Refresh", command=self.refresh_log).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Clear Log", command=self.clear_log).pack(side=tk.LEFT, padx=5)
        ttk.Button(toolbar, text="Export", command=self.export_log).pack(side=tk.LEFT, padx=5)
        
        # Filter frame
        filter_frame = ttk.Frame(toolbar)
        filter_frame.pack(side=tk.RIGHT, padx=5)
        
        ttk.Label(filter_frame, text="Filter:").pack(side=tk.LEFT)
        self.filter_var = tk.StringVar()
        self.filter_var.trace('w', lambda *args: self.apply_filter())
        ttk.Entry(filter_frame, textvariable=self.filter_var).pack(side=tk.LEFT, padx=5)
        
        # Log viewer
        self.log_text = ScrolledText(self, wrap=tk.WORD, font=('Consolas', 10))
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        
        # Status bar
        self.status_var = tk.StringVar()
        status = ttk.Label(self, textvariable=self.status_var, style="Status.TLabel")
        status.pack(fill=tk.X, padx=5, pady=2)

    def load_log(self):
        """Load the installation log file."""
        log_file = os.path.join(os.path.dirname(sys.argv[0]), "..", "install.log")
        try:
            if os.path.exists(log_file):
                with open(log_file, 'r') as f:
                    content = f.read()
                self.log_content = content
                self.apply_filter()
                self.status_var.set(f"Log loaded successfully - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            else:
                self.status_var.set("No log file found")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load log file: {e}")
            self.status_var.set("Error loading log file")

    def apply_filter(self):
        """Apply filter to log content."""
        self.log_text.delete('1.0', tk.END)
        filter_text = self.filter_var.get().lower()
        
        if hasattr(self, 'log_content'):
            lines = self.log_content.split('\n')
            filtered_lines = []
            
            for line in lines:
                if filter_text in line.lower():
                    filtered_lines.append(line)
            
            self.log_text.insert('1.0', '\n'.join(filtered_lines))
            
            # Highlight filter matches
            if filter_text:
                self.highlight_text(filter_text)

    def highlight_text(self, text):
        """Highlight matching text in the log viewer."""
        if not text:
            return
            
        start_pos = '1.0'
        while True:
            start_pos = self.log_text.search(text, start_pos, tk.END, nocase=True)
            if not start_pos:
                break
                
            end_pos = f"{start_pos}+{len(text)}c"
            self.log_text.tag_add('highlight', start_pos, end_pos)
            self.log_text.tag_config('highlight', background='yellow')
            
            start_pos = end_pos

    def refresh_log(self):
        """Refresh the log content."""
        self.load_log()
        self.after(5000, self.refresh_log)

    def clear_log(self):
        """Clear the log file."""
        if messagebox.askyesno("Clear Log", "Are you sure you want to clear the log?"):
            log_file = os.path.join(os.path.dirname(sys.argv[0]), "..", "install.log")
            try:
                with open(log_file, 'w') as f:
                    f.write("")
                self.load_log()
                self.status_var.set("Log cleared successfully")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to clear log: {e}")

    def export_log(self):
        """Export the log to a file."""
        from tkinter import filedialog
        filename = filedialog.asksaveasfilename(
            defaultextension=".log",
            filetypes=[("Log files", "*.log"), ("Text files", "*.txt"), ("All files", "*.*")],
            initialfile=f"keithley_install_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        )
        
        if filename:
            try:
                with open(filename, 'w') as f:
                    f.write(self.log_text.get('1.0', tk.END))
                self.status_var.set(f"Log exported to {filename}")
            except Exception as e:
                messagebox.showerror("Error", f"Failed to export log: {e}")

def main():
    app = LogViewer()
    app.mainloop()

if __name__ == '__main__':
    main()
