import os
import hashlib
import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from loguru import logger
from app.db.sqlite_meta import SQLiteMetadataDB

class DocumentScanner(FileSystemEventHandler):
    def __init__(self, watch_dir: str, meta_db: SQLiteMetadataDB, callback=None):
        self.watch_dir = watch_dir
        self.meta_db = meta_db
        self.callback = callback
        self.observer = Observer()
        os.makedirs(self.watch_dir, exist_ok=True)

    def calculate_file_hash(self, file_path: str) -> str:
        """Calculate the SHA-256 hash of a file."""
        sha256_hash = hashlib.sha256()
        try:
            with open(file_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            return sha256_hash.hexdigest()
        except Exception as e:
            logger.error(f"Error hashing file {file_path}: {e}")
            return ""

    def process_file(self, file_path: str):
        """Process a single file: hash it and update metadata DB."""
        if not os.path.isfile(file_path):
            return

        # Simple filter for supported extensions
        if not file_path.lower().endswith(('.pdf', '.md', '.docx', '.txt')):
             return

        file_hash = self.calculate_file_hash(file_path)
        if not file_hash:
            return

        # If it needs processing (new or changed)
        needs_processing = self.meta_db.add_or_update_document(file_path, file_hash, "Pending")
        
        if needs_processing and self.callback:
            try:
                self.callback(file_path)
            except Exception as e:
                logger.error(f"Error in processing callback for {file_path}: {e}")
                self.meta_db.update_status(file_path, "Failed")

    def scan_existing(self):
        """Perform a cold scan of the directory on startup."""
        logger.info(f"Performing initial cold scan of {self.watch_dir}...")
        for root, _, files in os.walk(self.watch_dir):
            for file in files:
                file_path = os.path.join(root, file)
                self.process_file(file_path)

    def on_created(self, event):
        if not event.is_directory:
            logger.debug(f"File created event: {event.src_path}")
            self.process_file(event.src_path)

    def on_modified(self, event):
         if not event.is_directory:
            logger.debug(f"File modified event: {event.src_path}")
            self.process_file(event.src_path)

    def start(self, background: bool = True):
        """Start the watchdog observer."""
        self.scan_existing()
        self.observer.schedule(self, self.watch_dir, recursive=True)
        self.observer.start()
        logger.info(f"Started monitoring {self.watch_dir}")
        if not background:
             try:
                 while True:
                     time.sleep(1)
             except KeyboardInterrupt:
                 self.stop()

    def stop(self):
        """Stop the watchdog observer."""
        self.observer.stop()
        self.observer.join()
        logger.info(f"Stopped monitoring {self.watch_dir}")
