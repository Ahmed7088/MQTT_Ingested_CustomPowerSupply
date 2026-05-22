import ctypes
import logging

logger = logging.getLogger(__name__)

# Windows API constants
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

class SleepInhibitor:
    """
    Utility to prevent Windows from entering sleep mode or turning off the display
    during long-running experiments.
    """
    def __init__(self):
        self._inhibited = False

    def inhibit(self):
        """Prevent system and display sleep."""
        if not self._inhibited:
            try:
                # ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                ctypes.windll.kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
                self._inhibited = True
                logger.info("Sleep inhibition activated.")
            except Exception as e:
                logger.warning("Failed to inhibit sleep: %s", e)

    def permit(self):
        """Allow the system to sleep normally."""
        if self._inhibited:
            try:
                # Clear all flags by just sending ES_CONTINUOUS
                ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
                self._inhibited = False
                logger.info("Sleep inhibition deactivated.")
            except Exception as e:
                logger.warning("Failed to permit sleep: %s", e)
