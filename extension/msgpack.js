// Minimal MessagePack decoder (enough to read binary game frames). Returns undefined on failure.
(function (root) {
  function decode(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    let pos = 0;
    const td = new TextDecoder();
    const str = (n) => { const s = td.decode(bytes.subarray(pos, pos + n)); pos += n; return s; };
    const arr = (n) => { const a = []; for (let i = 0; i < n; i++) a.push(read()); return a; };
    const map = (n) => { const o = {}; for (let i = 0; i < n; i++) { const k = read(); o[k] = read(); } return o; };
    const bin = (n) => { const b = bytes.slice(pos, pos + n); pos += n; return b; };
    function read() {
      if (pos >= bytes.length) throw new Error("eof");
      const b = bytes[pos++];
      if (b <= 0x7f) return b;
      if (b >= 0x80 && b <= 0x8f) return map(b & 0x0f);
      if (b >= 0x90 && b <= 0x9f) return arr(b & 0x0f);
      if (b >= 0xa0 && b <= 0xbf) return str(b & 0x1f);
      if (b >= 0xe0) return b - 0x100;
      let v;
      switch (b) {
        case 0xc0: return null;
        case 0xc2: return false;
        case 0xc3: return true;
        case 0xc4: v = view.getUint8(pos); pos += 1; return bin(v);
        case 0xc5: v = view.getUint16(pos); pos += 2; return bin(v);
        case 0xc6: v = view.getUint32(pos); pos += 4; return bin(v);
        case 0xca: v = view.getFloat32(pos); pos += 4; return v;
        case 0xcb: v = view.getFloat64(pos); pos += 8; return v;
        case 0xcc: return bytes[pos++];
        case 0xcd: v = view.getUint16(pos); pos += 2; return v;
        case 0xce: v = view.getUint32(pos); pos += 4; return v;
        case 0xcf: v = Number(view.getBigUint64(pos)); pos += 8; return v;
        case 0xd0: v = view.getInt8(pos); pos += 1; return v;
        case 0xd1: v = view.getInt16(pos); pos += 2; return v;
        case 0xd2: v = view.getInt32(pos); pos += 4; return v;
        case 0xd3: v = Number(view.getBigInt64(pos)); pos += 8; return v;
        case 0xd9: v = bytes[pos++]; return str(v);
        case 0xda: v = view.getUint16(pos); pos += 2; return str(v);
        case 0xdb: v = view.getUint32(pos); pos += 4; return str(v);
        case 0xdc: v = view.getUint16(pos); pos += 2; return arr(v);
        case 0xdd: v = view.getUint32(pos); pos += 4; return arr(v);
        case 0xde: v = view.getUint16(pos); pos += 2; return map(v);
        case 0xdf: v = view.getUint32(pos); pos += 4; return map(v);
        case 0xd4: pos += 2; return null; case 0xd5: pos += 3; return null;
        case 0xd6: pos += 5; return null; case 0xd7: pos += 9; return null; case 0xd8: pos += 17; return null;
        case 0xc7: v = bytes[pos]; pos += 2 + v; return null;
        case 0xc8: v = view.getUint16(pos); pos += 3 + v; return null;
        case 0xc9: v = view.getUint32(pos); pos += 5 + v; return null;
      }
      throw new Error("bad byte " + b);
    }
    try {
      const v = read();
      return pos === bytes.length ? v : undefined;
    } catch (e) { return undefined; }
  }
  root.LorcanaMsgpack = { decode };
})(typeof globalThis !== "undefined" ? globalThis : this);
