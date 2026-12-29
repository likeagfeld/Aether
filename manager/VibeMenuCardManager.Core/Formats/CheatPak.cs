// Aether Card Manager, GPL-3.0-or-later.
// Reads, writes and merges CHEATS.PAK, every game's cheats; the same format and rules as tools/omsat/cheatpak.py.
namespace VibeMenuCardManager.Core.Formats;

public sealed record Cheat(string Name, byte Flags, List<(uint Addr, ushort Value, byte Cmd)> Codes)
{
    public bool On => (Flags & CheatPak.COn) != 0 && (Flags & (CheatPak.CHeader | CheatPak.CReq)) == 0;
    /// <summary>The variants of a cheat such as "Player 1 is ...": each has its own address and value for every code. Codes
    /// then holds the first one's. Null for an ordinary cheat.</summary>
    public List<CheatVariant>? Variants { get; init; }
    /// <summary>True when each variant has an amount, such as "x 50".</summary>
    public bool HasAmounts { get; init; }
}

/// <param name="Amount">An index into CheatPak.Amounts.</param>
public sealed record CheatVariant(string? Label, List<(uint Addr, ushort Value)> Fields, bool On = false, int Amount = 0);

public sealed record CheatRecord(uint MasterAddr, ushort MasterValue, byte Flags, uint Location, ushort Cache4, List<Cheat> Cheats)
{
    /// <summary>How many cheats are on.</summary>
    public int OnCount => Cheats.Count(c => c.On);
}

/// <param name="Merged">Keys in both files.</param>
/// <param name="KeptCardOnly">Keys only on the card.</param>
/// <param name="KeptUnfitted">Keys whose merge did not fit the limits; the card's record stays.</param>
/// <param name="OldError">Why the card's file could not be read; it is then set aside, not used.</param>
/// <param name="Narrowed">Cheats that were on and are not after the merge.</param>
/// <param name="Unreadable">The card's records that could not be read; the file is then set aside as well.</param>
public sealed record CheatMergeReport(int Merged, int KeptCardOnly, List<string> KeptUnfitted, string? OldError, int Narrowed = 0,
                                      List<string>? Unreadable = null)
{
    public List<string> Unreadable { get; init; } = Unreadable ?? [];
}

public static partial class CheatPak
{
    public static readonly byte[] Magic = "OMSATCHT"u8.ToArray();
    public const string Name = "CHEATS.PAK", NewName = "CHEATS.PAK.NEW", BakName = "CHEATS.BAK";
    // These limits and the version must be the same in cheatpak.py and menu/src/cheatpak.h. The console adds a changed
    // record at the end of the file, where the last good one for a game counts; Write makes one file without such an end.
    public const int Row = 24, RecHdr = 20, MaxCheats = 255, MaxCodes = 512, MaxName = 30;
    public const int MaxRec = 16384, MaxPool = 12288, MaxVariants = 255;
    public const int MaxFile = 0x01000000;                                          // 16 MB, only against nonsense
    public const ushort Version = 3;                                               // 1 and 2 can still be read
    public const int TailHdr = 28;
    static readonly byte[] TailMagic = "OMCT"u8.ToArray();
    public const uint PakDate = 20261124;
    public const byte GMaster = 0x01, GCwx = 0x02, GJhl = 0x04, GVar = 0x08, GLocJhl = 0x10;   // GLocJhl: the place was checked with JHL
    // How the cheats fit under JHL, for the console alone. GJNoIgr has no bit of its own: it is the two others together.
    public const byte GJNoCh = 0x20, GJOne = 0x40, GNoCwx = 0x80, GJNoIgr = GJNoCh | GJOne;
    public const byte COn = 0x01, CUser = 0x02, CHeader = 0x04, CVar = 0x08;
    public const byte CReq = 0x10;     // a required cheat: on together with any other, never switched by hand
    public const byte VA16 = 0x01, VA32 = 0x02, VVal = 0x04;

    static int CompareKeys(string a, string b) => CommonHeader.KeyBytes(a).AsSpan().SequenceCompareTo(CommonHeader.KeyBytes(b));

    /// <summary>Writes the file: rows sorted by key, equal records stored once, and no row for a game without cheats.</summary>
    public static byte[] Write(IReadOnlyDictionary<string, CheatRecord> records, uint date = PakDate)
    {
        var keys = records.Where(kv => kv.Value.Cheats.Count > 0).Select(kv => kv.Key).ToList();
        keys.Sort(CompareKeys);
        int dataOff = 64 + Row * keys.Count;
        var rows = new byte[Row * keys.Count];
        var data = new List<byte>();
        var offsets = new Dictionary<string, int>();
        for (int i = 0; i < keys.Count; i++)
        {
            var blob = EncodeRecord(records[keys[i]]);
            string content = Convert.ToBase64String(blob);
            if (!offsets.TryGetValue(content, out int off)) { offsets[content] = off = dataOff + data.Count; data.AddRange(blob); }
            CommonHeader.KeyBytes(keys[i]).CopyTo(rows, i * Row);
            Be.Put32(rows, i * Row + 16, (uint)off);
            Be.Put32(rows, i * Row + 20, (uint)blob.Length);
        }
        var hdr = new CommonHeader(Magic, (uint)keys.Count, 64, (uint)rows.Length, (uint)dataOff, (uint)data.Count, date,
                                   CommonHeader.Crc32(rows), [(0, 0), (0, 0), (0, 0)], Version);
        byte[] file = [.. hdr.Pack(), .. rows, .. data];
        if (file.Length > MaxFile) throw new FormatException($"CHEATS.PAK would be {file.Length} B, over {MaxFile}");
        return file;
    }

    /// <summary>The index: (key, offset, length), checked as the menu does.</summary>
    public static List<(string Key, int Off, int Len)> ReadIndex(byte[] data)
    {
        var h = CommonHeader.Unpack(data);
        if ((long)h.DataOff + h.DataSize > MaxFile) throw new FormatException($"base is {(long)h.DataOff + h.DataSize} B, over {MaxFile}");   // what the console added has no limit
        if (!h.Magic.AsSpan().SequenceEqual(Magic)) throw new FormatException("magic: not OMSATCHT");
        if (h.Version is < 1 or > Version || h.HeaderSize != 64) throw new FormatException("version / header size");
        if (h.TableOff != 64 || h.TableSize != (long)Row * h.Count || h.DataOff != 64 + h.TableSize) throw new FormatException("table layout");
        if ((long)h.DataOff + h.DataSize > data.Length) throw new FormatException("range: data past the end of the file");
        if (h.Sections.Any(s => s.Off != 0 || s.Size != 0)) throw new FormatException("section table not zero");
        var rows = data.AsSpan(64, (int)h.TableSize);
        if (CommonHeader.Crc32(rows) != h.TableCrc) throw new FormatException("table CRC");
        var index = new List<(string, int, int)>();
        byte[]? prev = null;
        for (int i = 0; i < h.Count; i++)
        {
            var key = rows.Slice(i * Row, 16).ToArray();
            uint off = Be.Get32(rows, i * Row + 16), length = Be.Get32(rows, i * Row + 20);
            if (prev != null && key.AsSpan().SequenceCompareTo(prev) <= 0) throw new FormatException($"index not sorted / duplicate key at row {i}");
            if (off % 4 != 0 || off < h.DataOff || (long)off + length > (long)h.DataOff + h.DataSize) throw new FormatException($"row {i}: record out of range");
            prev = key;
            index.Add((CommonHeader.KeyStr(key), (int)off, (int)length));
        }
        return index;
    }

    /// <summary>The records in the index, without what the console added.</summary>
    public static Dictionary<string, CheatRecord> ReadBase(byte[] data) =>
        ReadIndex(data).ToDictionary(r => r.Key, r => DecodeRecord(data.AsSpan(r.Off, r.Len)));

    /// <summary>The records the console added after the index, in order; null means the game's record was removed. Stops at
    /// the first damaged one.</summary>
    public static List<(string Key, CheatRecord? Record)> ReadTail(byte[] data)
    {
        var h = CommonHeader.Unpack(data);
        var entries = new List<(string, CheatRecord?)>();
        if (h.Version == 1) return entries;
        long at = (long)h.DataOff + h.DataSize;
        while (at + TailHdr <= data.Length)
        {
            if (!data.AsSpan((int)at, 4).SequenceEqual(TailMagic)) break;
            uint length = Be.Get32(data, (int)at + 20), crc = Be.Get32(data, (int)at + 24);
            if (length > MaxRec || at + TailHdr + length > data.Length) break;
            var blob = data.AsSpan((int)at + TailHdr, (int)length);
            if (CommonHeader.Crc32(blob) != crc) break;                 // cut off while it was written: this one and all after it do not count
            CheatRecord? record = null;
            if (length > 0)
            {
                try { record = DecodeRecord(blob); }
                catch (Exception e) when (e is FormatException or ArgumentException) { break; }
            }
            entries.Add((CommonHeader.KeyStr(data.AsSpan((int)at + 4, 16).ToArray()), record));
            at += TailHdr + length + (-(TailHdr + length) & 3);
        }
        return entries;
    }

    /// <summary>Read for an update of the card: a record that cannot be read is reported instead of failing the whole file,
    /// unless the console added a good one later.</summary>
    public static (Dictionary<string, CheatRecord> Records, List<string> Unreadable) ReadSalvage(byte[] data)
    {
        var recs = new Dictionary<string, CheatRecord>();
        var bad = new HashSet<string>();
        foreach (var (k, off, len) in ReadIndex(data))
        {
            try { recs[k] = DecodeRecord(data.AsSpan(off, len)); }
            catch (Exception e) when (e is FormatException or ArgumentException or IndexOutOfRangeException) { bad.Add(k); }
        }
        foreach (var (k, r) in ReadTail(data))
        {
            bad.Remove(k);
            if (r == null) recs.Remove(k); else recs[k] = r;
        }
        var keys = bad.ToList();
        keys.Sort(CompareKeys);
        return (recs, keys);
    }

    /// <summary>A free name for setting the file aside: CHEATS.BAK, CHEATS2.BAK and so on. An earlier one is never
    /// replaced.</summary>
    public static string BakNameFor(string dir)
    {
        for (int n = 1; ; n++)
        {
            string name = n == 1 ? BakName : $"CHEATS{n}.BAK";
            if (!File.Exists(Path.Combine(dir, name)) && !Directory.Exists(Path.Combine(dir, name))) return name;
        }
    }

    /// <summary>Every game's cheats as they count now.</summary>
    public static Dictionary<string, CheatRecord> Read(byte[] data)
    {
        var recs = ReadBase(data);
        foreach (var (k, r) in ReadTail(data))
            if (r == null) recs.Remove(k); else recs[k] = r;
        return recs;
    }

    /// <summary>One record as the console adds it; without cheats it removes the game's.</summary>
    public static byte[] TailEntry(string key, CheatRecord? r)
    {
        byte[] blob = r != null && r.Cheats.Count > 0 ? EncodeRecord(r) : [];
        var entry = new byte[TailHdr + blob.Length];
        TailMagic.CopyTo(entry, 0);
        CommonHeader.KeyBytes(key).CopyTo(entry, 4);
        Be.Put32(entry, 20, (uint)blob.Length);
        Be.Put32(entry, 24, CommonHeader.Crc32(blob));
        blob.CopyTo(entry, TailHdr);
        return entry;
    }

    /// <summary>How many cheats are on, by key; empty when the file cannot be read, as the menu refuses it too.</summary>
    public static Dictionary<string, int> OnCounts(byte[]? data)
    {
        if (data == null) return [];
        try { return Read(data).ToDictionary(kv => kv.Key, kv => kv.Value.OnCount); }
        catch (Exception e) when (e is FormatException or ArgumentException) { return []; }
    }

    /// <summary>The card's file; CHEATS.PAK.NEW only when there is no CHEATS.PAK, which means a write was cut off.</summary>
    public static byte[]? ReadCardCopy(string vibemenuDir)
    {
        foreach (var n in new[] { Name, NewName })
        {
            string path = Path.Combine(vibemenuDir, n);
            if (File.Exists(path)) return File.ReadAllBytes(path);
        }
        return null;
    }
}
