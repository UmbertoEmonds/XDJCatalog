"""Lecteur de PIONEER/rekordbox/export.pdb (format DeviceSQL, documenté par Deep Symmetry /
crate-digger), sans dépendance externe."""
import struct

T_TRACKS, T_GENRES, T_ARTISTS, T_ALBUMS, T_LABELS, T_KEYS = 0, 1, 2, 3, 4, 5
T_PLAYLIST_TREE, T_PLAYLIST_ENTRIES = 7, 8

# Index des chaînes dans une ligne de la table des pistes
S_COMMENT, S_TITLE, S_FILENAME, S_FILEPATH = 16, 17, 19, 20


class PDB:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()
        self.page_len, num_tables = struct.unpack_from("<II", self.data, 4)
        self.tables = {}
        for i in range(num_tables):
            t, _, first, last = struct.unpack_from("<IIII", self.data, 0x1C + 16 * i)
            self.tables[t] = (first, last)

    def rows(self, table):
        """Renvoie l'offset absolu de chaque ligne présente dans la table."""
        if table not in self.tables:
            return
        first, last = self.tables[table]
        page_idx, seen = first, set()
        while page_idx not in seen:
            seen.add(page_idx)
            base = page_idx * self.page_len
            if base + self.page_len > len(self.data):
                break
            (next_page,) = struct.unpack_from("<I", self.data, base + 12)
            n_small, flags = self.data[base + 24], self.data[base + 27]
            (n_large,) = struct.unpack_from("<H", self.data, base + 34)
            if flags & 0x40 == 0:  # page de données
                n = n_large if n_small < n_large != 0x1FFF else n_small
                heap = base + 0x28
                end = base + self.page_len
                for g in range((n + 15) // 16):
                    gbase = end - g * 0x24
                    (present,) = struct.unpack_from("<H", self.data, gbase - 4)
                    for j in range(min(16, n - g * 16)):
                        if present & (1 << j):
                            (ofs,) = struct.unpack_from("<H", self.data, gbase - 6 - 2 * j)
                            yield heap + ofs
            if page_idx == last:
                break
            page_idx = next_page

    def string(self, pos):
        kind = self.data[pos]
        if kind & 1:  # ASCII court : longueur encodée dans le premier octet
            n = (kind >> 1) - 1
            return self.data[pos + 1 : pos + 1 + n].decode("ascii", "replace")
        (length,) = struct.unpack_from("<H", self.data, pos + 1)
        raw = self.data[pos + 4 : pos + length]
        if kind == 0x90:
            return raw.decode("utf-16-le", "replace").rstrip("\x00")
        return raw.decode("latin-1", "replace").rstrip("\x00")

    def u32(self, pos):
        return struct.unpack_from("<I", self.data, pos)[0]

    def u16(self, pos):
        return struct.unpack_from("<H", self.data, pos)[0]


def load(pdb):
    def id_name(table, name_ofs):
        out = {}
        for r in pdb.rows(table):
            out[pdb.u32(r)] = pdb.string(r + name_ofs)
        return out

    genres = id_name(T_GENRES, 4)
    labels = id_name(T_LABELS, 4)
    keys = id_name(T_KEYS, 8)

    artists = {}
    for r in pdb.rows(T_ARTISTS):
        sub = pdb.u16(r)
        ofs = pdb.u16(r + 0x0A) if sub == 0x64 else pdb.data[r + 9]
        artists[pdb.u32(r + 4)] = pdb.string(r + ofs)

    albums = {}
    for r in pdb.rows(T_ALBUMS):
        sub = pdb.u16(r)
        ofs = pdb.u16(r + 0x16) if sub == 0x84 else pdb.data[r + 0x15]
        albums[pdb.u32(r + 12)] = pdb.string(r + ofs)

    tracks = {}
    for r in pdb.rows(T_TRACKS):
        s = lambda i: pdb.string(r + pdb.u16(r + 0x5E + 2 * i))
        tid = pdb.u32(r + 0x48)
        tracks[tid] = {
            "id": tid,
            "title": s(S_TITLE) or s(S_FILENAME),
            "artist": artists.get(pdb.u32(r + 0x44), ""),
            "album": albums.get(pdb.u32(r + 0x40), ""),
            "genre": genres.get(pdb.u32(r + 0x3C), ""),
            "label": labels.get(pdb.u32(r + 0x28), ""),
            "key": keys.get(pdb.u32(r + 0x20), ""),
            "bpm": round(pdb.u32(r + 0x38) / 100, 1),
            "year": pdb.u16(r + 0x50),
            "duration": pdb.u16(r + 0x54),
            "rating": pdb.data[r + 0x59],
            "comment": s(S_COMMENT),
            "path": s(S_FILEPATH),
        }

    nodes = {}
    for r in pdb.rows(T_PLAYLIST_TREE):
        nodes[pdb.u32(r + 12)] = {
            "id": pdb.u32(r + 12),
            "parent": pdb.u32(r),
            "sort": pdb.u32(r + 8),
            "folder": pdb.u32(r + 16) != 0,
            "name": pdb.string(r + 20),
        }

    entries = {}
    for r in pdb.rows(T_PLAYLIST_ENTRIES):
        idx, tid, pid = pdb.u32(r), pdb.u32(r + 4), pdb.u32(r + 8)
        entries.setdefault(pid, []).append((idx, tid))

    playlists = []

    def walk(parent, path):
        children = sorted((n for n in nodes.values() if n["parent"] == parent), key=lambda n: n["sort"])
        for n in children:
            full = path + [n["name"]]
            if n["folder"]:
                walk(n["id"], full)
            else:
                items = sorted(entries.get(n["id"], []))
                playlists.append({
                    "path": full,
                    # Le XDJ numérote les morceaux d'une playlist dans l'ordre rekordbox, à partir de 1
                    "tracks": [[pos, tid] for pos, (_, tid) in enumerate(items, 1) if tid in tracks],
                })

    walk(0, [])
    return tracks, playlists
