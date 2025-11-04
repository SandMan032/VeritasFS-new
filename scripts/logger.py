import logging
import os
from typing import Optional
import sys
import io

# Initialize colorama where available to ensure ANSI sequences render on Windows
try:
    import colorama
    # autoreset keeps colors from bleeding across log lines in some terminals
    colorama.init(autoreset=True)
except Exception:
    colorama = None


class ColoredFormatter(logging.Formatter):
    """Formatter that adds ANSI colors to levelnames/messages for console output.

    The FileHandler should use the plain formatter so logs on disk don't contain
    ANSI escape sequences.
    """
    COLORS = {
        'DEBUG': '\u001b[37m',    # light gray
        'INFO': '\u001b[36m',     # cyan
        'WARNING': '\u001b[33m',  # yellow
        'ERROR': '\u001b[31m',    # red
        'CRITICAL': '\u001b[41m', # red background
    }
    RESET = '\u001b[0m'

    def format(self, record: logging.LogRecord) -> str:
        # Avoid permanently mutating the record because the same LogRecord is
        # passed to all handlers (including file handlers). Temporarily set
        # levelname and message, call the parent formatter, then restore.
        orig_levelname = record.levelname
        try:
            color = self.COLORS.get(orig_levelname, '')
            colored_level = f"{color}{orig_levelname}{self.RESET}" if color else orig_levelname
            colored_msg = f"{color}{record.getMessage()}{self.RESET}" if color else record.getMessage()

            record.levelname = colored_level
            # record.getMessage() uses record.msg and record.args; keep original msg/args
            record_msg_backup = getattr(record, 'msg', None)
            record.msg = colored_msg

            formatted = super().format(record)
        finally:
            # restore originals
            record.levelname = orig_levelname
            if 'record_msg_backup' in locals():
                record.msg = record_msg_backup
        return formatted


def get_logger(name: str = __name__, logfile: str = 'logs/demo.log', level: int = logging.INFO):
    os.makedirs(os.path.dirname(logfile), exist_ok=True)
    logger = logging.getLogger(name)
    # Always (re)configure handlers to ensure our console handler uses a
    # safe TextIOWrapper that replaces unencodable characters. Some callers
    # may import logging or create loggers before this module is initialized;
    # removing existing handlers avoids leaving an unsafe StreamHandler in place.
    if logger.handlers:
        for h in list(logger.handlers):
            try:
                logger.removeHandler(h)
            except Exception:
                pass
    logger.setLevel(level)

    plain_fmt = logging.Formatter('%(asctime)s %(levelname)s %(name)s: %(message)s')
    colored_fmt = ColoredFormatter('%(asctime)s %(levelname)s %(name)s: %(message)s')

    # Console handler (colorized)
    # Wrap the stderr buffer with a TextIOWrapper that replaces characters
    # that can't be encoded by the terminal encoding to avoid UnicodeEncodeError
    # Create a stream wrapper that will replace unencodable characters
    # when writing to the console. Prefer using the underlying buffer if
    # available (sys.stderr.buffer) so the wrapper controls encoding/errors.
    stream = None
    try:
        raw = getattr(sys.stderr, 'buffer', None)
        if raw is not None:
            stream = io.TextIOWrapper(raw, encoding=(sys.stderr.encoding or 'utf-8'), errors='replace')
        else:
            # If no buffer, wrap sys.stderr itself but ensure errors='replace'
            stream = io.TextIOWrapper(io.BytesIO(), encoding=(sys.stderr.encoding or 'utf-8'), errors='replace')
            # write initial content of sys.stderr? skip — fallback behavior.
    except Exception:
        stream = None

    if stream is not None:
        sh = logging.StreamHandler(stream=stream)
    else:
        sh = logging.StreamHandler()
    sh.setFormatter(colored_fmt)
    logger.addHandler(sh)

    # File handler (plain text) - explicitly use UTF-8 to preserve unicode in logs
    fh = logging.FileHandler(logfile, encoding='utf-8')
    fh.setFormatter(plain_fmt)
    logger.addHandler(fh)

    return logger
