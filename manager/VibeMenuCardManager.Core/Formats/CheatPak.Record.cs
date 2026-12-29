// Aether Card Manager, GPL-3.0-or-later.
// CheatPak: one game's record as bytes and back.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public static partial class CheatPak
{
    static bool Printable(ReadOnlySpan<byte> text) { foreach (var x in text) if (x < 0x20 || x > 0x7E) return false; return true; }

    public static byte[] EncodeRecord(CheatRecord r)
    {
        if (r.Cheats.Count > MaxCheats) throw new FormatException($"{r.Cheats.Count} cheats, over {MaxCheats}");
        int ncodes = r.Cheats.Sum(c => c.Codes.Count);
        if (ncodes > MaxCodes) throw new FormatException($"{ncodes} codes, over {MaxCodes}");
        bool hasVariants = r.Cheats.Any(c => c.Variants != null);
        var body = new List<byte>(256);
        var head = new byte[16];
        Be.Put32(head, 0, r.MasterAddr); Be.Put16(head, 4, r.MasterValue);
        head[6] = hasVariants ? (byte)(r.Flags | GVar) : (byte)(r.Flags & ~GVar); head[7] = (byte)r.Cheats.Count;
        Be.Put32(head, 8, r.Location); Be.Put16(head, 12, (ushort)ncodes); Be.Put16(head, 14, r.Cache4);
        body.AddRange(head);
        foreach (var c in r.Cheats) AddCheatRow(body, c);
        var code = new byte[8];
        foreach (var c in r.Cheats)
            foreach (var (address, value, cmd) in c.Codes)
            {
                Be.Put32(code, 0, address); Be.Put16(code, 4, value); code[6] = cmd; code[7] = 0;
                body.AddRange(code);
            }
        if (hasVariants)
        {
            var pool = EncodePool(r.Cheats);
            if (pool.Length > MaxPool) throw new FormatException($"variants pool {pool.Length} B, over {MaxPool}");
            body.Add((byte)(pool.Length >> 8)); body.Add((byte)pool.Length); body.AddRange(pool);
        }
        while ((body.Count + 4) % 4 != 0) body.Add(0);
        if (body.Count + 4 > MaxRec) throw new FormatException($"record {body.Count + 4} B, over {MaxRec}");
        var bytes = body.ToArray();
        var record = new byte[4 + bytes.Length];
        Be.Put32(record, 0, CommonHeader.Crc32(bytes));
        bytes.CopyTo(record, 4);
        return record;
    }

    /// <summary>A cheat's row: its flags, how many codes it has, and its name.</summary>
    static void AddCheatRow(List<byte> body, Cheat c)
    {
        var name = Encoding.ASCII.GetBytes(c.Name);
        if (name.Length is < 1 or > MaxName || !Printable(name) || Encoding.ASCII.GetString(name) != c.Name)
            throw new FormatException($"cheat name '{c.Name}': 1-{MaxName} printable ASCII bytes");
        if ((c.Flags & CHeader) != 0 && (c.Codes.Count > 0 || (c.Flags & COn) != 0 || c.Variants != null))
            throw new FormatException($"header row '{c.Name}' has codes or is on");
        if ((c.Flags & CHeader) == 0 && c.Codes.Count is < 1 or > 255)
            throw new FormatException($"cheat '{c.Name}': 1-255 codes");
        if (c.Variants != null && (c.Flags & CUser) != 0) throw new FormatException($"user cheat '{c.Name}' with variants");
        body.Add(c.Variants != null ? (byte)(c.Flags | CVar) : (byte)(c.Flags & ~CVar));
        body.Add((byte)c.Codes.Count); body.Add((byte)name.Length); body.AddRange(name);
    }

    public static CheatRecord DecodeRecord(ReadOnlySpan<byte> b)
    {
        if (b.Length < RecHdr || b.Length % 4 != 0 || b.Length > MaxRec) throw new FormatException($"record length {b.Length}");
        if (CommonHeader.Crc32(b[4..]) != Be.Get32(b, 0)) throw new FormatException("record CRC");
        uint masterAddr = Be.Get32(b, 4), location = Be.Get32(b, 12);
        ushort masterValue = Be.Get16(b, 8), cache4 = Be.Get16(b, 18);
        byte flags = b[10];
        int cheatCount = b[11], codeCount = Be.Get16(b, 16);
        if (cheatCount > MaxCheats || codeCount > MaxCodes) throw new FormatException("record counts");
        int at = RecHdr;
        var cheats = ReadCheatRows(b, ref at, cheatCount, flags, codeCount);
        if ((flags & GVar) != 0) cheats = ReadPool(b, ref at, cheats);
        for (int i = 0; i < cheats.Count; i++) cheats[i] = cheats[i] with { Flags = (byte)(cheats[i].Flags & ~CVar) };
        if (b.Length - at > 3) throw new FormatException("non-zero padding");
        for (; at < b.Length; at++) if (b[at] != 0) throw new FormatException("non-zero padding");
        return new CheatRecord(masterAddr, masterValue, (byte)(flags & ~GVar), location, cache4, cheats);
    }

    /// <summary>The cheats' rows and then the codes of all of them.</summary>
    static List<Cheat> ReadCheatRows(ReadOnlySpan<byte> b, ref int at, int cheatCount, byte recordFlags, int codeCount)
    {
        var cheats = new List<Cheat>();
        var counts = new List<int>();
        for (int i = 0; i < cheatCount; i++)
        {
            if (at + 3 > b.Length) throw new FormatException("cheat row past the record");
            byte flags = b[at];
            int codes = b[at + 1], length = b[at + 2];
            if (length is < 1 or > MaxName || at + 3 + length > b.Length || !Printable(b.Slice(at + 3, length))) throw new FormatException("cheat name");
            if ((codes != 0 && (flags & CHeader) != 0) || (codes == 0 && (flags & (CHeader | COn)) != CHeader))
                throw new FormatException("cheat code count / header flag");
            if ((flags & CVar) != 0 && ((recordFlags & GVar) == 0 || (flags & (CHeader | CUser)) != 0)) throw new FormatException("variant cheat flags");
            cheats.Add(new Cheat(Encoding.ASCII.GetString(b.Slice(at + 3, length)), flags, []));
            counts.Add(codes);
            at += 3 + length;
        }
        if (counts.Sum() != codeCount || at + 8 * codeCount > b.Length) throw new FormatException("code table");
        for (int i = 0; i < cheats.Count; i++)
            for (int n = 0; n < counts[i]; n++, at += 8)
                cheats[i].Codes.Add((Be.Get32(b, at), Be.Get16(b, at + 4), b[at + 6]));
        return cheats;
    }

    static List<Cheat> ReadPool(ReadOnlySpan<byte> b, ref int at, List<Cheat> cheats)
    {
        if (at + 2 > b.Length) throw new FormatException("variants pool past the record");
        int length = Be.Get16(b, at);
        if (length < 1 || length > MaxPool || at + 2 + length > b.Length || !cheats.Any(c => (c.Flags & CVar) != 0)) throw new FormatException("variants pool length");
        var pool = b.Slice(at + 2, length);
        at += 2 + length;
        var read = new List<Cheat>(cheats);
        try { DecodePool(pool, read); }
        catch (Exception e) when (e is FormatException or ArgumentOutOfRangeException or IndexOutOfRangeException)
        {
            // the older layout; when that fails too, report the error for the present one
            read = new List<Cheat>(cheats);
            try { DecodePool(pool, read, legacy: true); }
            catch (Exception e2) when (e2 is FormatException or ArgumentOutOfRangeException or IndexOutOfRangeException)
            {
                throw e is FormatException ? e : new FormatException($"variants pool: {e.Message}");
            }
        }
        return read;
    }
}
