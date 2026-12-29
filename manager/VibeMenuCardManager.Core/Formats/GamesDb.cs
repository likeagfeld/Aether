// Aether Card Manager, GPL-3.0-or-later.
// Reads and writes GAMES.DB, by the same rules as tools/omsat/gamesdb.py. Reads versions 1 and 2, writes only 2.
using System.Globalization;
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed class GameRecord
{
    public required string Key;
    public required string TitleEn;
    public string TitleRom = "", Maker = "";
    public int DiscCount = 1, Genre = 0xFF, RegionFlags, Players, Peripherals, Year;
    public uint Date;
    public int LoaderHint, CompatFlags, CompatRegions;      // at 0x2E, 0x2F and 0x34 in version 1, 0x25 to 0x27 in version 2
    public string CompatNote = "";                         // at 0x30, or 0x1C in version 2
    /// <summary>True when TitleEn is the player's own title; only such a title is shown in place of the file name.</summary>
    public bool IsUserTitle;                                // bit 0 of 0x35, or of 0x28 in version 2
}

public sealed record GamesDbData(List<GameRecord> Records, List<string> Genres, Dictionary<string, string> Aliases, uint BuildDate);

public static class GamesDb
{
    /// <summary>The size of a record and the version that Write gives.</summary>
    public const int Rec = 44, Version = 2;
    /// <summary>The menu refuses a larger file (OM_LW_GAMESDB_MAX - 4): the memory after it belongs to Aether Online.</summary>
    public const int ConsoleMax = 0x26000 - 4;

    public static int RegionFlagsFrom(string area) =>
        area.ToUpperInvariant().Distinct().Sum(c => "JTUEB".IndexOf(c) is int i and >= 0 ? 1 << i : 0);

    /// <summary>The region bits as letters, such as "JU".</summary>
    public static string RegionLettersFrom(int flags) =>
        new(Enumerable.Range(0, 5).Where(i => (flags & (1 << i)) != 0).Select(i => "JTUEB"[i]).ToArray());

    public static int PeriphFlagsFrom(string s) =>
        s.ToUpperInvariant().Distinct().Sum(c => "JAMKST".IndexOf(c) is int i and >= 0 ? 1 << i : 0);

    /// <summary>The text without accents, and '?' for other characters: the menu's font has only ASCII. Python's version
    /// differs for characters beyond 0xFFFF and some rare marks; both start from ASCII titles so far.</summary>
    public static string AsciiFold(string s)
    {
        var o = new StringBuilder();
        foreach (var ch in s.Normalize(NormalizationForm.FormKD))
        {
            var cat = CharUnicodeInfo.GetUnicodeCategory(ch);
            if (cat is UnicodeCategory.NonSpacingMark or UnicodeCategory.SpacingCombiningMark or UnicodeCategory.EnclosingMark) continue;
            o.Append(ch < 128 ? ch : '?');
        }
        return o.ToString();
    }

    sealed class Pool
    {
        public readonly List<byte> Buf = [0];
        readonly Dictionary<string, uint> _index = new() { [""] = 0 };

        public uint Add(string s)
        {
            s = AsciiFold(s);
            if (!_index.TryGetValue(s, out var off))
            {
                _index[s] = off = (uint)Buf.Count;
                Buf.AddRange(Encoding.ASCII.GetBytes(s));
                Buf.Add(0);
            }
            return off;
        }
    }

    /// <summary>The date with the year put into it: a year that is not the date's own is written as year * 10000.</summary>
    public static uint V2Date(GameRecord r) => r.Year != 0 && r.Year != r.Date / 10000 ? (uint)r.Year * 10000 : r.Date;

    static int KeyCmp(string a, string b) => CommonHeader.KeyBytes(a).AsSpan().SequenceCompareTo(CommonHeader.KeyBytes(b));

    public static byte[] Write(IEnumerable<GameRecord> records, IReadOnlyList<string> genres,
                               IReadOnlyDictionary<string, string> aliases, uint buildDate)
    {
        var recs = records.ToList();
        recs.Sort((a, b) => KeyCmp(a.Key, b.Key));
        if (recs.Select(r => r.Key).Distinct().Count() != recs.Count) throw new ArgumentException("duplicate keys in GAMES.DB input");
        var pool = new Pool();
        var table = new byte[Rec * recs.Count];
        for (int i = 0; i < recs.Count; i++)
        {
            var r = recs[i];
            var t = table.AsSpan(Rec * i, Rec);
            CommonHeader.KeyBytes(r.Key).CopyTo(t);
            Be.Put32(t, 0x10, pool.Add(r.TitleEn));         // the texts go into the pool in gamesdb.py's order: title, maker, note
            Be.Put32(t, 0x14, pool.Add(r.Maker));
            Be.Put32(t, 0x18, V2Date(r));
            Be.Put32(t, 0x1C, pool.Add(r.CompatNote));
            Be.Put16(t, 0x20, (ushort)r.Peripherals);
            t[0x22] = (byte)r.Genre; t[0x23] = (byte)r.RegionFlags; t[0x24] = (byte)r.Players;
            t[0x25] = (byte)r.LoaderHint; t[0x26] = (byte)r.CompatFlags; t[0x27] = (byte)r.CompatRegions;
            t[0x28] = (byte)(r.IsUserTitle ? 1 : 0);        // 0x29 to 0x2B are reserved
        }
        var genre = new List<byte>(new byte[2]);
        Be.Put16(System.Runtime.InteropServices.CollectionsMarshal.AsSpan(genre), 0, (ushort)genres.Count);
        foreach (var g in genres) { genre.AddRange(Encoding.ASCII.GetBytes(AsciiFold(g))); genre.Add(0); }
        var alias = new List<byte>();
        foreach (var (a, c) in aliases.OrderBy(kv => kv.Key, Comparer<string>.Create(KeyCmp)))
        {
            alias.AddRange(CommonHeader.KeyBytes(a));
            alias.AddRange(CommonHeader.KeyBytes(c));
        }
        uint tOff = CommonHeader.Size, gOff = tOff + (uint)table.Length, aOff = gOff + (uint)genre.Count, pOff = aOff + (uint)alias.Count;
        var h = new CommonHeader(CommonHeader.Gdb, (uint)recs.Count, tOff, (uint)table.Length, pOff, (uint)pool.Buf.Count,
            buildDate, CommonHeader.Crc32(table), [(gOff, (uint)genre.Count), (aOff, (uint)alias.Count), (pOff, (uint)pool.Buf.Count)],
            Version);
        byte[] o = [.. h.Pack(), .. table, .. genre, .. alias, .. pool.Buf];
        if (o.Length > ConsoleMax)          // never write a file the menu refuses
            throw new FormatException($"GAMES.DB would be {o.Length} B, over the menu's {ConsoleMax} B (SPEC 5.9)");
        return o;
    }

    public static GamesDbData Read(byte[] data) => CommonHeader.Guard(() => ReadCore(data));

    /// <summary>The file's version; the menu refuses version 1.</summary>
    public static int FileVersion(byte[] data) => CommonHeader.Guard(() => (int)CommonHeader.Validate(data, CommonHeader.Gdb, 1, Version).Version);

    /// <summary>A version 1 file as version 2; a version 2 file unchanged.</summary>
    public static byte[] ToV2(byte[] data)
    {
        if (FileVersion(data) == Version) return data;
        var db = Read(data);
        return Write(db.Records, db.Genres, db.Aliases, db.BuildDate);
    }

    static GamesDbData ReadCore(byte[] dataArr)
    {
        ReadOnlySpan<byte> data = dataArr;
        if (data.Length > ConsoleMax) throw new FormatException($"size: {data.Length} B is over the menu's {ConsoleMax} B (SPEC 5.9)");
        var h = CommonHeader.Validate(data, CommonHeader.Gdb, 1, Version);
        int size = h.Version == 1 ? 64 : Rec;
        if (h.TableSize != (long)size * h.Count) throw new FormatException($"table size != {size} * count");
        var pool = data.Slice((int)h.DataOff, (int)h.DataSize);
        var recs = new List<GameRecord>();
        for (int i = 0; i < h.Count; i++)
        {
            var t = data.Slice((int)h.TableOff + size * i, size);
            if (h.Version == 2)
            {
                string title = CommonHeader.CStr(pool, Be.Get32(t, 0x10), Encoding.ASCII);
                uint date = Be.Get32(t, 0x18);
                recs.Add(new GameRecord
                {
                    Key = CommonHeader.KeyStr(t[..16]), TitleEn = title, TitleRom = title,
                    Maker = CommonHeader.CStr(pool, Be.Get32(t, 0x14), Encoding.ASCII), Date = date, Year = (int)(date / 10000),
                    CompatNote = CommonHeader.CStr(pool, Be.Get32(t, 0x1C), Encoding.ASCII), Peripherals = Be.Get16(t, 0x20),
                    Genre = t[0x22], RegionFlags = t[0x23], Players = t[0x24], LoaderHint = t[0x25], CompatFlags = t[0x26],
                    CompatRegions = t[0x27], IsUserTitle = (t[0x28] & 1) != 0,
                });
                continue;
            }
            recs.Add(new GameRecord
            {
                Key = CommonHeader.KeyStr(t[..16]), DiscCount = t[0x10], Genre = t[0x11], RegionFlags = t[0x12], Players = t[0x13],
                Peripherals = Be.Get16(t, 0x14), Year = Be.Get16(t, 0x16), Date = Be.Get32(t, 0x18),
                TitleEn = CommonHeader.CStr(pool, Be.Get32(t, 0x1C), Encoding.ASCII),
                TitleRom = CommonHeader.CStr(pool, Be.Get32(t, 0x20), Encoding.ASCII),
                Maker = CommonHeader.CStr(pool, Be.Get32(t, 0x24), Encoding.ASCII),
                LoaderHint = t[0x2E], CompatFlags = t[0x2F], CompatNote = CommonHeader.CStr(pool, Be.Get32(t, 0x30), Encoding.ASCII),
                CompatRegions = t[0x34], IsUserTitle = (t[0x35] & 1) != 0,
            });
        }
        var (gOff, gSize) = h.Sections[0];
        var (aOff, aSize) = h.Sections[1];
        for (int i = 1; i < recs.Count; i++)          // the menu searches the table by halves, so the keys must be sorted
            if (KeyCmp(recs[i - 1].Key, recs[i].Key) >= 0)
                throw new FormatException($"order: record {i} ({recs[i].Key}) is not after {recs[i - 1].Key}");
        if (gSize < 2) throw new FormatException("genre table shorter than its count");
        var gsec = data.Slice((int)gOff, (int)gSize);
        int n = Be.Get16(gsec, 0);
        var genres = Encoding.ASCII.GetString(gsec[2..]).Split('\0').Take(n).ToList();
        var aliases = new Dictionary<string, string>();
        string? prev = null;
        for (int i = 0; i < aSize / 32; i++)
        {
            var row = data.Slice((int)aOff + 32 * i, 32);
            string ak = CommonHeader.KeyStr(row[..16]);
            if (prev != null && KeyCmp(prev, ak) >= 0) throw new FormatException($"order: alias {i} ({ak}) is not after {prev}");
            prev = ak;
            aliases[CommonHeader.KeyStr(row[..16])] = CommonHeader.KeyStr(row[16..]);
        }
        return new GamesDbData(recs, genres, aliases, h.BuildDate);
    }

    /// <summary>Gives records without a date the one from the disc's header, by key (YYYYMMDD). The same bytes come back
    /// when nothing changes.</summary>
    public static (byte[] Data, int Filled) FillDates(byte[] data, IReadOnlyDictionary<string, uint> dates)
    {
        var db = Read(data);
        var byKey = db.Records.ToDictionary(r => r.Key);
        int n = 0;
        foreach (var (key, d) in dates.OrderBy(kv => kv.Key, StringComparer.Ordinal))
            if (byKey.TryGetValue(db.Aliases.GetValueOrDefault(key, key), out var r) && r.Year == 0 && r.Date == 0)
            {
                r.Year = (int)(d / 10000); r.Date = d;
                n++;
            }
        return n == 0 ? (data, 0) : (Write(db.Records, db.Genres, db.Aliases, db.BuildDate), n);
    }
}
