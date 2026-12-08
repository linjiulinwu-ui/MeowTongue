"""Lossless Han text representation with an ASCII path and a Unicode fallback."""

COMMON = "的一是在不了有和人这中大为上个国我以要他时来用们生到作地于出就分对成会可主发年动同工也能下过子说产种面而方后多定，。？！、：；…"
COMMON_START = 0x80
GRID_START = 0xC0
GRID_STOP = 0xE0
ROW_START = 0xA1
COLUMNS = 94
ROWS = 87
UTF8_PAIR = 0xF5
_COMMON_BYTES = {char: COMMON_START + index for index, char in enumerate(COMMON)}


def encode(text: str) -> bytes:
    """Use one byte for ASCII or a listed character, and two for a grid cell."""
    output = bytearray()
    for char in text:
        value = ord(char)
        if value < COMMON_START:
            output.append(value)
        elif char in _COMMON_BYTES:
            output.append(_COMMON_BYTES[char])
        else:
            try:
                grid = char.encode("gb2312")
            except UnicodeEncodeError:
                raw = char.encode("utf-8")
                if len(raw) == 2:
                    output.append(UTF8_PAIR)
                output.extend(raw)
            else:
                row, column = grid
                index = (row - ROW_START) * COLUMNS + column - ROW_START
                output.extend((GRID_START + (index >> 8), index & 0xFF))
    return bytes(output)


def decode(data: bytes) -> str:
    """Read complete characters and reject reserved bytes or undefined grid cells."""
    output = []
    offset = 0
    while offset < len(data):
        lead = data[offset]
        offset += 1
        if lead < COMMON_START:
            output.append(chr(lead))
        elif lead < GRID_START:
            output.append(COMMON[lead - COMMON_START])
        elif lead < GRID_STOP:
            if offset == len(data):
                raise ValueError("truncated Han grid cell")
            index = ((lead - GRID_START) << 8) | data[offset]
            row, column = divmod(index, COLUMNS)
            if row >= ROWS:
                raise ValueError("invalid Han grid cell")
            output.append(bytes((row + ROW_START, column + ROW_START)).decode("gb2312"))
            offset += 1
        elif lead == UTF8_PAIR:
            pair = data[offset:offset + 2]
            if len(pair) != 2 or not 0xC2 <= pair[0] <= 0xDF:
                raise ValueError("invalid Han UTF-8 pair")
            output.append(pair.decode("utf-8"))
            offset += 2
        elif lead < UTF8_PAIR:
            tail = 2 if lead < 0xF0 else 3
            output.append(data[offset - 1:offset + tail].decode("utf-8"))
            offset += tail
        else:
            raise ValueError("reserved Han text byte")
    return "".join(output)
