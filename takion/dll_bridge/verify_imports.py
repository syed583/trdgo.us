"""Read-only PE check; never loads or executes the extension or vendor DLLs."""
import struct
import sys
from pathlib import Path


class PE:
    def __init__(self, path):
        self.data = Path(path).read_bytes()
        pe = self.u32(60)
        self.machine = struct.unpack_from('<H', self.data, pe + 4)[0]
        assert self.machine == 0x8664, 'Expected x64 PE'
        count = struct.unpack_from('<H', self.data, pe + 6)[0]
        size = struct.unpack_from('<H', self.data, pe + 20)[0]
        self.optional = pe + 24
        self.sections = [struct.unpack_from('<IIII', self.data, self.optional + size + i * 40 + 8) for i in range(count)]

    def u32(self, offset):
        return struct.unpack_from('<I', self.data, offset)[0]

    def offset(self, rva):
        for virtual_size, virtual_address, raw_size, raw_address in self.sections:
            if virtual_address <= rva < virtual_address + max(virtual_size, raw_size):
                return raw_address + rva - virtual_address
        return rva

    def string(self, rva):
        start = self.offset(rva)
        return self.data[start:self.data.index(b'\0', start)].decode()

    def imports(self):
        cursor = self.offset(self.u32(self.optional + 120))
        result = {}
        while any(self.data[cursor:cursor + 20]):
            original, _, _, name, first = struct.unpack_from('<5I', self.data, cursor)
            thunk = self.offset(original or first)
            entries = []
            while True:
                rva = struct.unpack_from('<Q', self.data, thunk)[0]
                thunk += 8
                if not rva:
                    break
                entries.append('#' + str(rva & 65535) if rva >> 63 else self.string(rva + 2))
            result[self.string(name)] = entries
            cursor += 20
        return result

    def exports(self):
        directory = self.offset(self.u32(self.optional + 112))
        base = self.u32(directory + 16)
        count = self.u32(directory + 20)
        table = self.offset(self.u32(directory + 28))
        result = {'#' + str(base + i) for i in range(count) if self.u32(table + i * 4)}
        count = self.u32(directory + 24)
        names = self.offset(self.u32(directory + 32))
        result.update(self.string(self.u32(names + i * 4)) for i in range(count))
        return result

    def ordinal_names(self):
        """'#<ordinal>' -> exported name, for the exports that have a name."""
        directory = self.offset(self.u32(self.optional + 112))
        base = self.u32(directory + 16)
        count = self.u32(directory + 24)
        names = self.offset(self.u32(directory + 32))
        ordinals = self.offset(self.u32(directory + 36))
        return {'#' + str(base + struct.unpack_from('<H', self.data, ordinals + i * 2)[0]):
                self.string(self.u32(names + i * 4)) for i in range(count)}


if __name__ == '__main__':
    runtime = Path(sys.argv[1])
    bridge = PE(Path(__file__).parent / 'bin/TakionBridge.dll')
    missing = []
    checked = 0
    for name, symbols in bridge.imports().items():
        target = runtime / name
        if target.exists():
            exports = PE(target).exports()
            absent = set(symbols) - exports
            missing.extend((name, symbol) for symbol in absent)
            checked += 1
            print(name, len(symbols), 'imports;', len(absent), 'missing')
    assert checked >= 7, 'Expected vendor modules not found'
    assert not missing, missing
    print('PASS: vendor imports resolve by name/ordinal. DLL NOT loaded; behavior still requires demo testing.')
