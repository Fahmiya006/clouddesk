"""UUID version 7 generator.

UUIDv7 starts with a timestamp, so new IDs sort after old ones. That keeps
database indexes efficient and lets us page through lists by ID.
(Python 3.14 adds uuid.uuid7(); this small helper works on 3.12.)
"""

import os
import time
import uuid


def uuid7() -> uuid.UUID:
    timestamp_ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10), "big")  # 80 random bits

    value = (timestamp_ms & ((1 << 48) - 1)) << 80  # 48-bit timestamp
    value |= 0x7 << 76  # version 7
    value |= ((rand >> 68) & 0xFFF) << 64  # 12 random bits
    value |= 0b10 << 62  # RFC 4122 variant
    value |= rand & ((1 << 62) - 1)  # 62 random bits
    return uuid.UUID(int=value)
