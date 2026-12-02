"""Report the object memory changes caused by replacing a buffer."""

from chekad.domain import AttributeProfile
from chekad.memory import measure_attribute_changes


class Buffer:
    """Hold an application-owned byte buffer."""

    def __init__(self) -> None:
        """Allocate the initial buffer."""
        self.data = bytearray(256)

    def resize(self, a_bytes: int) -> None:
        """Replace the buffer with a new allocation."""
        self.data = bytearray(a_bytes)


if __name__ == "__main__":
    buffer = Buffer()
    profiles: list[AttributeProfile] = []
    measure_attribute_changes(buffer.resize, buffer, profiles.append)(1024)
    for profile in profiles:
        print(f"Reachable bytes: {profile.before_bytes} -> {profile.after_bytes}")
        for change in profile.changes:
            print(f"{change.attribute}: {change.delta_bytes:+} bytes")
