"""Package full-memory CMD games for the LDOS/XTRSHARD boot disk."""

# XTRSHARD occupies the top of RAM in our configured Model III boot disk.
# Reserve the top 2 KiB until LDOS has finished loading and closed the file.
DRIVER_START = 0xF800


def cmd_records(data):
    """Read CMD records, including the special 256-byte load-block lengths."""
    offset = 0
    while offset < len(data):
        if offset + 2 > len(data):
            raise ValueError("Truncated CMD record header")
        kind, length = data[offset:offset + 2]
        offset += 2
        length = length or 256
        if kind == 1 and length < 3:
            length += 256
        payload = data[offset:offset + length]
        if len(payload) != length:
            raise ValueError("Truncated CMD record payload")
        offset += length
        yield kind, payload
        if kind == 2:
            if length != 2 or offset != len(data):
                raise ValueError("Expected a final two-byte CMD transfer record")
            return
    raise ValueError("CMD has no transfer record")


def load_records(address, data):
    result = bytearray()
    for offset in range(0, len(data), 250):
        block = data[offset:offset + 250]
        result.extend(bytes([1, len(block) + 2]))
        result.extend((address + offset).to_bytes(2, "little"))
        result.extend(block)
    return result


def defer_high_memory(data):
    """Stage high RAM in an unused game-memory gap, then copy after DOS exits.

    All original load addresses contain their original bytes at game entry.
    The game must run independently of LDOS after replacing the disk driver.
    """
    memory = bytearray(65536)
    occupied = bytearray(65536)
    records = list(cmd_records(data))
    for kind, payload in records:
        if kind == 1:
            address = int.from_bytes(payload[:2], "little")
            block = payload[2:]
            end = address + len(block)
            if end > 65536:
                raise ValueError("CMD load record wraps past FFFFh")
            memory[address:end] = block
            occupied[address:end] = b"\x01" * len(block)
        elif kind != 2:
            raise ValueError("Deferred loading requires CMD load/transfer records only")

    high = occupied.find(1, DRIVER_START)
    if high < 0:
        return data
    end = occupied.rfind(1) + 1
    if not all(occupied[high:end]):
        raise ValueError("Deferred CMD high-memory region must be contiguous")
    block = memory[high:end]
    # DI; LD HL,stage; LD DE,high; LD BC,length; LDIR; JP original_entry.
    stub_length = 15
    required = len(block) + stub_length
    stage = occupied.find(bytes(required), 0x5200, DRIVER_START)
    if stage < 0:
        raise ValueError("No unused CMD memory gap for deferred loading")
    entry = stage + len(block)
    stub = (b"\xf3\x21" + stage.to_bytes(2, "little") +
            b"\x11" + high.to_bytes(2, "little") +
            b"\x01" + len(block).to_bytes(2, "little") +
            b"\xed\xb0\xc3" + records[-1][1])
    result = bytearray()
    for kind, payload in records:
        if kind == 1:
            address = int.from_bytes(payload[:2], "little")
            if address + len(payload) - 2 <= DRIVER_START:
                result.extend(bytes([1, len(payload) % 256]) + payload)
            elif address < DRIVER_START:
                result.extend(load_records(address, payload[2:2 + DRIVER_START - address]))
    result.extend(load_records(stage, block + stub))
    result.extend(b"\x02\x02" + entry.to_bytes(2, "little"))
    return bytes(result)
