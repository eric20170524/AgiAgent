import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

class SafeTimedRotatingFileHandler(TimedRotatingFileHandler):
    """A TimedRotatingFileHandler that handles rollover failures (like PermissionError on Windows) gracefully.
    
    On Windows, if another process holds the file, standard rollover raises PermissionError and closes 
    the stream. This class catches the exception and restores/reopens the stream to the current log file
    so logging can continue.
    """
    def doRollover(self):
        try:
            super().doRollover()
        except Exception:
            try:
                if not self.stream:
                    self.stream = self._open()
            except Exception:
                pass

def get_trace_logger() -> logging.Logger:
    """Get the execution path trace logger (去黑盒化链路追踪)."""
    log_dir = Path.home() / ".nanobot" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    
    logger = logging.getLogger("nanobot.tracer")
    if logger.handlers:
        return logger
        
    logger.setLevel(logging.INFO)
    
    formatter = logging.Formatter(
        fmt='%(asctime)s | [%(levelname)s] | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    try:
        file_handler = SafeTimedRotatingFileHandler(
            log_dir / "trace.log",
            when="midnight",
            interval=1,
            backupCount=7,
            encoding='utf-8'
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        import sys
        sys.stderr.write(f"Warning: Failed to create trace logger for trace.log: {e}\n")
    
    # Prevent propagation to root logger to avoid polluting stdout
    logger.propagate = False
    
    return logger

trace_logger = get_trace_logger()
