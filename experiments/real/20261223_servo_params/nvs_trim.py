"""ESP32 のフラッシュの控えから、Meridian の EEPROM（NVS の名前空間 eeprom・キー eeprom の blob、540 バイト）を取り出し、
サーボのマウント・ID・回転の向き・トリムを読む（2026-12-23、機体 A・B・C の比較用。読むだけ）。

NVS の形式（ESP-IDF 4.x）: ページ 4096 バイト、先頭 32 バイトがヘッダ、次の 32 バイトが各エントリの状態（2 bit、10 = 書き込み済み）、
64 バイト目から 32 バイトのエントリが 126 個。エントリ: ns(1) type(1) span(1) chunk(1) crc(4) key(16) data(8)。
BLOB_DATA(0x42) の data は size(2)・予備(2)・crc(4) で、中身は続く span-1 個のエントリ。BLOB_IDX(0x48) は size(4)・chunk_count(1)・chunk_start(1)。
"""
import struct
import sys

NVS_OFF, NVS_LEN = 0x9000, 0x5000
PAGE = 4096


def entries(flash):
    nvs = flash[NVS_OFF:NVS_OFF + NVS_LEN]
    for p in range(NVS_LEN // PAGE):
        page = nvs[p * PAGE:(p + 1) * PAGE]
        state, seq = struct.unpack("<II", page[:8])
        if state in (0xFFFFFFFF,):          # 空のページ
            continue
        bitmap = page[32:64]
        i = 0
        while i < 126:
            st = (bitmap[i // 4] >> ((i % 4) * 2)) & 3
            e = page[64 + i * 32:64 + (i + 1) * 32]
            ns, typ, span, chunk = e[0], e[1], e[2], e[3]
            if st == 2 and typ != 0xFF and span >= 1:
                key = e[8:24].split(b"\0")[0].decode(errors="replace")
                payload = page[64 + (i + 1) * 32:64 + (i + span) * 32]
                yield {"page": p, "seq": seq, "idx": i, "ns": ns, "type": typ, "span": span, "chunk": chunk,
                       "key": key, "data": e[24:32], "payload": payload}
                i += span
            else:
                i += 1


def eeprom_blob(flash):
    es = list(entries(flash))
    ns_idx = {e["key"]: e["data"][0] for e in es if e["ns"] == 0 and e["type"] == 0x01}
    if "eeprom" not in ns_idx:
        raise RuntimeError(f"名前空間 eeprom が無い: {ns_idx}")
    n = ns_idx["eeprom"]
    mine = [e for e in es if e["ns"] == n and e["key"] == "eeprom"]
    idx = [e for e in mine if e["type"] == 0x48]
    data = [e for e in mine if e["type"] == 0x42]
    if idx:
        size, cnt, start = struct.unpack("<IBB", idx[-1]["data"][:6])
        chunks = sorted((e for e in data if start <= e["chunk"] < start + cnt), key=lambda e: e["chunk"])
        blob = b"".join(e["payload"][:struct.unpack("<H", e["data"][:2])[0]] for e in chunks)
        return blob[:size]
    old = [e for e in mine if e["type"] == 0x41]          # 古い形式の blob
    if old:
        size = struct.unpack("<H", old[-1]["data"][:2])[0]
        return old[-1]["payload"][:size]
    raise RuntimeError("eeprom の blob が無い")


def decode(blob):
    sav = struct.unpack("<270h", blob[:540])
    row1 = sav[90:180]
    L, R = [], []
    for i in range(15):
        for base, out in ((20, L), (50, R)):
            if base + 1 + i * 2 >= 90:
                continue
            w = row1[base + i * 2] & 0xFFFF
            out.append({"idx": i, "mount": w & 1, "id": (w >> 1) & 0x7F, "cw": 1 if (w >> 8) & 1 else -1,
                        "trim_deg": row1[base + 1 + i * 2] / 100.0})
    return L, R


if __name__ == "__main__":
    for path in sys.argv[1:]:
        blob = eeprom_blob(open(path, "rb").read())
        L, R = decode(blob)
        print(path, len(blob), "バイト")
        for side, rows in (("L", L), ("R", R)):
            print(" ", side, " ".join(f"{r['idx']}:{r['trim_deg']:+.2f}({'+' if r['cw'] > 0 else '-'}{'' if r['mount'] else ' 外'})" for r in rows[:11]))
