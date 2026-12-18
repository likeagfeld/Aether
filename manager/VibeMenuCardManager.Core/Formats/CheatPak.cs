// Aether Card Manager, GPL-3.0-or-later.
// CHEATS.PAK (contract/SPEC.md §5.15, magic OMSATCHT): every game's cheats, the user's on/off choices and user-added
// cheats in one file. A port of tools/omsat/cheatpak.py (encode/decode_record, write_pak, read_index, merge) plus the
// editor's one extra write rule (menu/launcher/chedit.c): a record emptied of cheats loses its row.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public sealed record Cheat(string Name, byte Flags, List<(uint Addr, ushort Value, byte Cmd)> Codes)
{
    public bool On => (Flags & CheatPak.COn) != 0 && (Flags & (CheatPak.CHeader | CheatPak.CReq)) == 0;
    /// <summary>Version 3: a variant cheat's variants (label or null: numbered), each its (address, value) per code
    /// and whether it is ticked; the cheat is on while any is, and a launch arms every ticked one. Codes are the first
    /// variant's (the template: the commands, an address's high half). Null for an ordinary cheat.</summary>
    public List<CheatVariant>? Variants { get; init; }
    /// <summary>Each variant has an amount (one code, a count, command 01 or 03): the checklist's "x 50".</summary>
    public bool HasAmounts { get; init; }
}

/// <param name="Amount">an index into CheatPak.Amounts: 0 the source's own value, else 1, 10, 50, 99</param>
public sealed record CheatVariant(string? Label, List<(uint Addr, ushort Value)> Fields, bool On = false, int Amount = 0);

public sealed record CheatRecord(uint MasterAddr, ushort MasterValue, byte Flags, uint Location, ushort Cache4, List<Cheat> Cheats)
{
    /// <summary>How many cheats are switched on (label rows never are): the "N cheats on" pill.</summary>
    public int OnCount => Cheats.Count(c => c.On);
}

/// <param name="Merged">keys in both files (the shipped record with the card's choices)</param>
/// <param name="KeptCardOnly">keys only on the card, kept as they are</param>
/// <param name="KeptUnfitted">keys whose merge broke the 255-cheat/512-code limits: the card's record kept</param>
/// <param name="OldError">why the card's copy's header or index did not read (none of it is then used, and it is kept
/// under CheatPak.BakNameFor's name)</param>
/// <param name="Narrowed">cheats on in the card's lists that became variants of one cheat with another one chosen
/// (a variant cheat runs one variant): cheatpak.py merge's "narrowed"</param>
/// <param name="Unreadable">the card's records that did not read, by key (cheatpak.py merge's "unreadable"): not used
/// (the shipped record stands for one, a card-only one is left out), every other record still merged; the card's copy
/// is then kept under CheatPak.BakNameFor's name</param>
public sealed record CheatMergeReport(int Merged, int KeptCardOnly, List<string> KeptUnfitted, string? OldError, int Narrowed = 0,
                                      List<string>? Unreadable = null)
{
    public List<string> Unreadable { get; init; } = Unreadable ?? [];
}

public static class CheatPak
{
    public static readonly byte[] Magic = "OMSATCHT"u8.ToArray();
    public const string Name = "CHEATS.PAK", NewName = "CHEATS.PAK.NEW", BakName = "CHEATS.BAK";
    // 0.2 (version 2): 128 cheats / 512 codes a game, no total cap (MaxFile is a sanity limit: nothing holds the whole
    // file on the console), and the console appends a game's new record after the base instead of rewriting the file
    // (cheatpak.py: "OMCT", key[16], u32 len, u32 crc32, record; len 0 = no record; the last good entry wins; the
    // scan stops at the first entry that does not check). Write gives a fresh base with no tail (a compaction).
    // Version 3 (variant cheats, cheatpak.py encode_pool): 255 cheats / 512 codes a game, a record at most 16 KB with
    // its variants pool at most 12 KB.
    public const int Row = 24, RecHdr = 20, MaxCheats = 255, MaxCodes = 512, MaxName = 30;
    public const int MaxRec = 16384, MaxPool = 12288, MaxVariants = 255;
    public const int MaxFile = 0x01000000;                                          // 16 MB: a sanity limit
    public const ushort Version = 3;                                               // 1 (0.1) and 2 still read
    public const int TailHdr = 28;
    static readonly byte[] TailMagic = "OMCT"u8.ToArray();
    public const uint PakDate = 20261124;
    public const byte GMaster = 0x01, GCwx = 0x02, GJhl = 0x04, GVar = 0x08, GLocJhl = 0x10;   // GLocJhl: location verified under JHL
    // 0.2, the JHL room (cheatpak.h): carried as they are, the console reads them. GJNoIgr: the in-game reset never fits
    // under JHL, the cheats do -- the pair JNoCh|JOne (no spare bit is left)
    public const byte GJNoCh = 0x20, GJOne = 0x40, GNoCwx = 0x80, GJNoIgr = GJNoCh | GJOne;
    public const byte COn = 0x01, CUser = 0x02, CHeader = 0x04, CVar = 0x08;
    public const byte CReq = 0x10;     // 0.2: required (required.json): armed first with any other cheat, never switched
    public const byte VA16 = 0x01, VA32 = 0x02, VVal = 0x04;

    /// <summary>cheatpak.py var_codes: variant k's codes (the template's commands).</summary>
    public static List<(uint Addr, ushort Value, byte Cmd)> VarCodes(Cheat c, int k) =>
        [.. c.Variants![k].Fields.Zip(c.Codes, (f, x) => (f.Addr, f.Value, x.Cmd))];

    /// <summary>cheatpak.py tick: variant k ticked or not; the cheat is on while any is.</summary>
    public static Cheat Tick(Cheat c, int k, bool on)
    {
        if (c.Variants == null || k < 0 || k >= c.Variants.Count) throw new ArgumentException($"cheat '{c.Name}': no variant {k}");
        var vs = c.Variants.Select((v, j) => j == k ? v with { On = on } : v).ToList();
        return c with { Variants = vs, Flags = vs.Any(v => v.On) ? (byte)(c.Flags | COn) : (byte)(c.Flags & ~COn), Codes = [.. c.Codes] };
    }

    /// <summary>cheatpak.py armed_codes: what a launch arms for c (every ticked variant's codes, in order).</summary>
    public static List<(uint Addr, ushort Value, byte Cmd)> ArmedCodes(Cheat c) =>
        c.Variants != null ? [.. Enumerable.Range(0, c.Variants.Count).Where(k => c.Variants[k].On)
                                  .SelectMany(k => c.HasAmounts ? [(VarCodes(c, k)[0].Addr, AmountValue(c, k), c.Codes[0].Cmd)] : VarCodes(c, k))]
            : (c.Flags & COn) != 0 ? [.. c.Codes] : [];

    /// <summary>cheatpak.py AMOUNTS: a variant's amount choices (0: the source's own value).</summary>
    public static readonly int[] Amounts = [0, 1, 10, 50, 99];
    public const byte KAmounts = 0x01;

    /// <summary>cheatpak.py amount_ok: one code a variant, command 01 or 03.</summary>
    public static bool AmountOk(Cheat c) => c.Variants != null && c.Codes.Count == 1 && c.Codes[0].Cmd is 0x01 or 0x03;

    /// <summary>cheatpak.py amount_value: the value variant k's code writes, clamped to the code's width.</summary>
    public static ushort AmountValue(Cheat c, int k)
    {
        ushort v = c.Variants![k].Fields[0].Value;
        int a = c.HasAmounts ? c.Variants[k].Amount : 0;
        return a == 0 ? v : (ushort)Math.Min(Amounts[a], c.Codes[0].Cmd == 0x03 ? 0xFF : 0xFFFF);
    }

    static List<byte> Masks(Cheat c)
    {
        var outl = new List<byte>();
        for (int j = 0; j < c.Codes.Count; j++)
        {
            var aa = c.Variants!.Select(v => v.Fields[j].Addr).Distinct().ToList();
            var vv = c.Variants!.Select(v => v.Fields[j].Value).Distinct().Count();
            byte m = 0;
            if (aa.Count > 1) m |= aa.Select(x => x >> 16).Distinct().Count() == 1 ? VA16 : VA32;
            if (vv > 1) m |= VVal;
            outl.Add(m);
        }
        return outl;
    }

    /// <summary>encode_pool: u16 nlabels, the labels; per variant cheat u8 nvar, a mask per code, and per variant its
    /// label index (u8 0xFF none, or u16 0xFFFF none past 255 labels) and its varying fields.</summary>
    static byte[] EncodePool(List<Cheat> cheats)
    {
        var labels = new List<string>();
        foreach (var c in cheats.Where(c => c.Variants != null))
            foreach (var v in c.Variants!)
                if (v.Label != null && !labels.Contains(v.Label)) labels.Add(v.Label);
        if (labels.Count > 0xFFFE) throw new FormatException($"{labels.Count} variant labels");
        bool wide = labels.Count > 255;
        var o = new List<byte> { (byte)(labels.Count >> 8), (byte)labels.Count };
        foreach (var lb in labels)
        {
            var b = Encoding.ASCII.GetBytes(lb);
            if (b.Length is < 1 or > MaxName || !Printable(b) || Encoding.ASCII.GetString(b) != lb)
                throw new FormatException($"variant label '{lb}': 1-{MaxName} printable ASCII bytes");
            o.Add((byte)b.Length); o.AddRange(b);
        }
        foreach (var c in cheats.Where(c => c.Variants != null))
        {
            int n = c.Variants!.Count;
            if (n is < 2 or > MaxVariants) throw new FormatException($"cheat '{c.Name}': {n} variants");
            if (c.Variants.Any(v => v.Fields.Count != c.Codes.Count)) throw new FormatException($"cheat '{c.Name}': a variant with another code count");
            if (!c.Codes.Select(x => (x.Addr, x.Value)).SequenceEqual(c.Variants[0].Fields)) throw new FormatException($"cheat '{c.Name}': its codes are not its first variant's");
            if (((c.Flags & COn) != 0) != c.Variants.Any(v => v.On)) throw new FormatException($"cheat '{c.Name}': on is not 'a variant ticked'");
            var ms = Masks(c);
            if (c.HasAmounts && (!AmountOk(c) || c.Variants.Any(v => v.Amount < 0 || v.Amount >= Amounts.Length)))
                throw new FormatException($"cheat '{c.Name}': amounts");
            o.Add((byte)n); o.Add(c.HasAmounts ? KAmounts : (byte)0); o.AddRange(ms);
            var bm = new byte[(n + 7) / 8];
            for (int k = 0; k < n; k++) if (c.Variants[k].On) bm[k >> 3] |= (byte)(1 << (k & 7));
            o.AddRange(bm);
            if (c.HasAmounts)
            {
                var ab = new byte[(n + 1) / 2];
                for (int k = 0; k < n; k++) ab[k >> 1] |= (byte)(c.Variants[k].Amount << (4 * (k & 1)));
                o.AddRange(ab);
            }
            foreach (var v in c.Variants)
            {
                int li = v.Label == null ? (wide ? 0xFFFF : 0xFF) : labels.IndexOf(v.Label);
                if (wide) { o.Add((byte)(li >> 8)); o.Add((byte)li); } else o.Add((byte)li);
                for (int j = 0; j < ms.Count; j++)
                {
                    var (a, val) = v.Fields[j];
                    if ((ms[j] & VA16) != 0) { o.Add((byte)(a >> 8)); o.Add((byte)a); }
                    else if ((ms[j] & VA32) != 0) { o.Add((byte)(a >> 24)); o.Add((byte)(a >> 16)); o.Add((byte)(a >> 8)); o.Add((byte)a); }
                    if ((ms[j] & VVal) != 0) { o.Add((byte)(val >> 8)); o.Add((byte)val); }
                }
            }
        }
        return [.. o];
    }

    /// <summary>decode_pool: the variant cheats of cheats (their codes the chosen variant's) with their variants.
    /// legacy: the block as version 3 had it before 2026-11-29 (no kind byte, so no amounts) -- cards built then carry
    /// it, and their consoles appended records in it; only DecodeRecord's fallback reads it, a write is always current.</summary>
    static void DecodePool(ReadOnlySpan<byte> b, List<Cheat> cheats, bool legacy = false)
    {
        int p = 2, nl = Be.Get16(b, 0);
        bool wide = nl > 255;
        int none = wide ? 0xFFFF : 0xFF;
        var labels = new List<string>();
        for (int k = 0; k < nl; k++)
        {
            if (p >= b.Length) throw new FormatException("variant label");
            int ln = b[p];
            if (ln is < 1 or > MaxName || p + 1 + ln > b.Length || !Printable(b.Slice(p + 1, ln))) throw new FormatException("variant label");
            labels.Add(Encoding.ASCII.GetString(b.Slice(p + 1, ln)));
            p += 1 + ln;
        }
        for (int i = 0; i < cheats.Count; i++)
        {
            var c = cheats[i];
            if ((c.Flags & CVar) == 0) continue;
            int hd = legacy ? 1 : 2;
            if (p + hd + c.Codes.Count > b.Length) throw new FormatException("variant cheat");
            int n = b[p], kind = legacy ? 0 : b[p + 1];
            var ms = b.Slice(p + hd, c.Codes.Count).ToArray();
            p += hd + c.Codes.Count;
            if (n < 2 || ms.Any(m => (m & ~7) != 0 || (m & 3) == 3) || (kind & ~KAmounts) != 0) throw new FormatException("variant cheat");
            bool amts = (kind & KAmounts) != 0;
            if (amts && (c.Codes.Count != 1 || c.Codes[0].Cmd is not (0x01 or 0x03))) throw new FormatException("variant amounts on a cheat that cannot have them");
            int tb = (n + 7) / 8;
            if (p + tb > b.Length) throw new FormatException("variant ticks");
            var bm = b.Slice(p, tb).ToArray();
            p += tb;
            if ((n & 7) != 0 && (bm[^1] >> (n & 7)) != 0) throw new FormatException("variant ticks");
            if (((c.Flags & COn) != 0) != bm.Any(x => x != 0)) throw new FormatException("variant cheat: on is not 'a variant ticked'");
            var am = new int[n];
            if (amts)
            {
                int ab = (n + 1) / 2;
                if (p + ab > b.Length) throw new FormatException("variant amounts");
                for (int k = 0; k < n; k++) am[k] = (b[p + (k >> 1)] >> (4 * (k & 1))) & 15;
                if ((n & 1) != 0 && (b[p + ab - 1] >> 4) != 0) throw new FormatException("variant amounts");
                if (am.Any(a => a >= Amounts.Length)) throw new FormatException("variant amount");
                p += ab;
            }
            var vs = new List<CheatVariant>();
            for (int v = 0; v < n; v++)
            {
                if (p + (wide ? 2 : 1) > b.Length) throw new FormatException("variants pool length");
                int li = wide ? Be.Get16(b, p) : b[p];
                p += wide ? 2 : 1;
                if (li != none && li >= labels.Count) throw new FormatException("variant label index");
                var fs = new List<(uint, ushort)>();
                for (int j = 0; j < ms.Length; j++)
                {
                    var (a, val, _) = c.Codes[j];
                    if ((ms[j] & VA16) != 0) { a = (a & 0xFFFF0000u) | Be.Get16(b, p); p += 2; }
                    else if ((ms[j] & VA32) != 0) { a = Be.Get32(b, p); p += 4; }
                    if ((ms[j] & VVal) != 0) { val = Be.Get16(b, p); p += 2; }
                    fs.Add((a, val));
                }
                vs.Add(new CheatVariant(li == none ? null : labels[li], fs, ((bm[v >> 3] >> (v & 7)) & 1) != 0, am[v]));
            }
            if (!c.Codes.Select(x => (x.Addr, x.Value)).SequenceEqual(vs[0].Fields)) throw new FormatException("variant cheat: its codes are not its first variant's");
            cheats[i] = c with { Variants = vs, HasAmounts = amts };
        }
        if (p != b.Length) throw new FormatException("variants pool length");
    }

    static bool Printable(ReadOnlySpan<byte> b) { foreach (var x in b) if (x < 0x20 || x > 0x7E) return false; return true; }

    public static byte[] EncodeRecord(CheatRecord r)
    {
        if (r.Cheats.Count > MaxCheats) throw new FormatException($"{r.Cheats.Count} cheats, over {MaxCheats}");
        int ncodes = r.Cheats.Sum(c => c.Codes.Count);
        if (ncodes > MaxCodes) throw new FormatException($"{ncodes} codes, over {MaxCodes}");
        bool var = r.Cheats.Any(c => c.Variants != null);
        var body = new List<byte>(256);
        var h = new byte[16];
        Be.Put32(h, 0, r.MasterAddr); Be.Put16(h, 4, r.MasterValue);
        h[6] = var ? (byte)(r.Flags | GVar) : (byte)(r.Flags & ~GVar); h[7] = (byte)r.Cheats.Count;
        Be.Put32(h, 8, r.Location); Be.Put16(h, 12, (ushort)ncodes); Be.Put16(h, 14, r.Cache4);
        body.AddRange(h);
        foreach (var c in r.Cheats)
        {
            var nm = Encoding.ASCII.GetBytes(c.Name);
            if (nm.Length is < 1 or > MaxName || !Printable(nm) || Encoding.ASCII.GetString(nm) != c.Name)
                throw new FormatException($"cheat name '{c.Name}': 1-{MaxName} printable ASCII bytes");
            if ((c.Flags & CHeader) != 0 && (c.Codes.Count > 0 || (c.Flags & COn) != 0 || c.Variants != null))
                throw new FormatException($"header row '{c.Name}' has codes or is on");
            if ((c.Flags & CHeader) == 0 && c.Codes.Count is < 1 or > 255)
                throw new FormatException($"cheat '{c.Name}': 1-255 codes");
            if (c.Variants != null && (c.Flags & CUser) != 0) throw new FormatException($"user cheat '{c.Name}' with variants");
            byte cf = c.Variants != null ? (byte)(c.Flags | CVar) : (byte)(c.Flags & ~CVar);
            body.Add(cf); body.Add((byte)c.Codes.Count); body.Add((byte)nm.Length); body.AddRange(nm);
        }
        var code = new byte[8];
        foreach (var c in r.Cheats)
            foreach (var (a, v, cmd) in c.Codes)
            {
                Be.Put32(code, 0, a); Be.Put16(code, 4, v); code[6] = cmd; code[7] = 0;
                body.AddRange(code);
            }
        if (var)
        {
            var pool = EncodePool(r.Cheats);
            if (pool.Length > MaxPool) throw new FormatException($"variants pool {pool.Length} B, over {MaxPool}");
            body.Add((byte)(pool.Length >> 8)); body.Add((byte)pool.Length); body.AddRange(pool);
        }
        while ((body.Count + 4) % 4 != 0) body.Add(0);
        if (body.Count + 4 > MaxRec) throw new FormatException($"record {body.Count + 4} B, over {MaxRec}");
        var b = body.ToArray();
        var out_ = new byte[4 + b.Length];
        Be.Put32(out_, 0, CommonHeader.Crc32(b));
        b.CopyTo(out_, 4);
        return out_;
    }

    public static CheatRecord DecodeRecord(ReadOnlySpan<byte> b)
    {
        if (b.Length < RecHdr || b.Length % 4 != 0 || b.Length > MaxRec) throw new FormatException($"record length {b.Length}");
        if (CommonHeader.Crc32(b[4..]) != Be.Get32(b, 0)) throw new FormatException("record CRC");
        uint ma = Be.Get32(b, 4); ushort mv = Be.Get16(b, 8); byte fl = b[10]; int nch = b[11];
        uint loc = Be.Get32(b, 12); int ncodes = Be.Get16(b, 16); ushort cache4 = Be.Get16(b, 18);
        if (nch > MaxCheats || ncodes > MaxCodes) throw new FormatException("record counts");
        var cheats = new List<Cheat>();
        var counts = new List<int>();
        int p = RecHdr;
        for (int i = 0; i < nch; i++)
        {
            if (p + 3 > b.Length) throw new FormatException("cheat row past the record");
            byte cf = b[p]; int cn = b[p + 1], ln = b[p + 2];
            if (ln is < 1 or > MaxName || p + 3 + ln > b.Length || !Printable(b.Slice(p + 3, ln))) throw new FormatException("cheat name");
            if ((cn != 0 && (cf & CHeader) != 0) || (cn == 0 && (cf & (CHeader | COn)) != CHeader))
                throw new FormatException("cheat code count / header flag");
            if ((cf & CVar) != 0 && ((fl & GVar) == 0 || (cf & (CHeader | CUser)) != 0)) throw new FormatException("variant cheat flags");
            string nm = Encoding.ASCII.GetString(b.Slice(p + 3, ln));
            p += 3 + ln;
            cheats.Add(new Cheat(nm, cf, []));
            counts.Add(cn);
        }
        if (counts.Sum() != ncodes || p + 8 * ncodes > b.Length) throw new FormatException("code table");
        for (int i = 0; i < cheats.Count; i++)
            for (int n = 0; n < counts[i]; n++, p += 8)
                cheats[i].Codes.Add((Be.Get32(b, p), Be.Get16(b, p + 4), b[p + 6]));
        if ((fl & GVar) != 0)
        {
            if (p + 2 > b.Length) throw new FormatException("variants pool past the record");
            int n = Be.Get16(b, p);
            if (n < 1 || n > MaxPool || p + 2 + n > b.Length || !cheats.Any(c => (c.Flags & CVar) != 0)) throw new FormatException("variants pool length");
            var cur = new List<Cheat>(cheats);
            try { DecodePool(b.Slice(p + 2, n), cur); }
            catch (Exception e) when (e is FormatException or ArgumentOutOfRangeException or IndexOutOfRangeException)
            {
                // the legacy block (no kind byte, pre-2026-11-29), else the current layout's error
                cur = new List<Cheat>(cheats);
                try { DecodePool(b.Slice(p + 2, n), cur, legacy: true); }
                catch (Exception e2) when (e2 is FormatException or ArgumentOutOfRangeException or IndexOutOfRangeException)
                {
                    throw e is FormatException ? e : new FormatException($"variants pool: {e.Message}");
                }
            }
            cheats = cur;
            p += 2 + n;
        }
        for (int i = 0; i < cheats.Count; i++) cheats[i] = cheats[i] with { Flags = (byte)(cheats[i].Flags & ~CVar) };
        if (b.Length - p > 3) throw new FormatException("non-zero padding");
        for (; p < b.Length; p++) if (b[p] != 0) throw new FormatException("non-zero padding");
        return new CheatRecord(ma, mv, (byte)(fl & ~GVar), loc, cache4, cheats);
    }

    static int KeyCmp(string a, string b) => CommonHeader.KeyBytes(a).AsSpan().SequenceCompareTo(CommonHeader.KeyBytes(b));

    /// <summary>write_pak: rows in key order (memcmp of the padded key), identical records stored once (the first
    /// key's copy, in key order), and -- the editor's rule -- a record with no cheats left gets no row.</summary>
    public static byte[] Write(IReadOnlyDictionary<string, CheatRecord> records, uint date = PakDate)
    {
        var keys = records.Where(kv => kv.Value.Cheats.Count > 0).Select(kv => kv.Key).ToList();
        keys.Sort(KeyCmp);
        int dataOff = 64 + Row * keys.Count;
        var rows = new byte[Row * keys.Count];
        var data = new List<byte>();
        var at = new Dictionary<string, int>();
        for (int i = 0; i < keys.Count; i++)
        {
            var blob = EncodeRecord(records[keys[i]]);
            string id = Convert.ToBase64String(blob);
            if (!at.TryGetValue(id, out int off)) { at[id] = off = dataOff + data.Count; data.AddRange(blob); }
            CommonHeader.KeyBytes(keys[i]).CopyTo(rows, i * Row);
            Be.Put32(rows, i * Row + 16, (uint)off);
            Be.Put32(rows, i * Row + 20, (uint)blob.Length);
        }
        var hdr = new CommonHeader(Magic, (uint)keys.Count, 64, (uint)rows.Length, (uint)dataOff, (uint)data.Count, date,
                                   CommonHeader.Crc32(rows), [(0, 0), (0, 0), (0, 0)], Version);
        byte[] outb = [.. hdr.Pack(), .. rows, .. data];
        if (outb.Length > MaxFile) throw new FormatException($"CHEATS.PAK would be {outb.Length} B, over {MaxFile}");
        return outb;
    }

    /// <summary>The header and index, checked as the menu checks them: (key, offset, length) rows.</summary>
    public static List<(string Key, int Off, int Len)> ReadIndex(byte[] data)
    {
        var h = CommonHeader.Unpack(data);
        if ((long)h.DataOff + h.DataSize > MaxFile) throw new FormatException($"base is {(long)h.DataOff + h.DataSize} B, over {MaxFile}");   // the tail has no cap
        if (!h.Magic.AsSpan().SequenceEqual(Magic)) throw new FormatException("magic: not OMSATCHT");
        if (h.Version is < 1 or > Version || h.HeaderSize != 64) throw new FormatException("version / header size");
        if (h.TableOff != 64 || h.TableSize != (long)Row * h.Count || h.DataOff != 64 + h.TableSize) throw new FormatException("table layout");
        if ((long)h.DataOff + h.DataSize > data.Length) throw new FormatException("range: data past the end of the file");
        if (h.Sections.Any(s => s.Off != 0 || s.Size != 0)) throw new FormatException("section table not zero");
        var rows = data.AsSpan(64, (int)h.TableSize);
        if (CommonHeader.Crc32(rows) != h.TableCrc) throw new FormatException("table CRC");
        var outl = new List<(string, int, int)>();
        byte[]? prev = null;
        for (int i = 0; i < h.Count; i++)
        {
            var kb = rows.Slice(i * Row, 16).ToArray();
            uint off = Be.Get32(rows, i * Row + 16), ln = Be.Get32(rows, i * Row + 20);
            if (prev != null && kb.AsSpan().SequenceCompareTo(prev) <= 0) throw new FormatException($"index not sorted / duplicate key at row {i}");
            if (off % 4 != 0 || off < h.DataOff || (long)off + ln > (long)h.DataOff + h.DataSize) throw new FormatException($"row {i}: record out of range");
            prev = kb;
            outl.Add((CommonHeader.KeyStr(kb), (int)off, (int)ln));
        }
        return outl;
    }

    /// <summary>The base records alone (the index), as a card build wrote them.</summary>
    public static Dictionary<string, CheatRecord> ReadBase(byte[] data) =>
        ReadIndex(data).ToDictionary(r => r.Key, r => DecodeRecord(data.AsSpan(r.Off, r.Len)));

    /// <summary>read_tail: the good entries the console appended after the base, in order (record null: the game's
    /// record removed). A version 1 file has none.</summary>
    public static List<(string Key, CheatRecord? Record)> ReadTail(byte[] data)
    {
        var h = CommonHeader.Unpack(data);
        var outl = new List<(string, CheatRecord?)>();
        if (h.Version == 1) return outl;
        long p = (long)h.DataOff + h.DataSize;
        while (p + TailHdr <= data.Length)
        {
            if (!data.AsSpan((int)p, 4).SequenceEqual(TailMagic)) break;
            uint n = Be.Get32(data, (int)p + 20), c = Be.Get32(data, (int)p + 24);
            if (n > MaxRec || p + TailHdr + n > data.Length) break;
            var blob = data.AsSpan((int)p + TailHdr, (int)n);
            if (CommonHeader.Crc32(blob) != c) break;                   // torn by a power cut: it and all after ignored
            CheatRecord? r = null;
            if (n > 0)
            {
                try { r = DecodeRecord(blob); }
                catch (Exception e) when (e is FormatException or ArgumentException) { break; }
            }
            outl.Add((CommonHeader.KeyStr(data.AsSpan((int)p + 4, 16).ToArray()), r));
            p += TailHdr + n + (-(TailHdr + n) & 3);
        }
        return outl;
    }

    /// <summary>cheatpak.py read_pak_salvage, for a card update: Read, except that a base record which does not decode is
    /// left out and its key reported instead of failing the whole file (a later good tail entry or removal for that
    /// key settles it). The header and index must still read (FormatException otherwise).</summary>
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
        keys.Sort(KeyCmp);
        return (recs, keys);
    }

    /// <summary>cheatpak.py bak_name: the first of CHEATS.BAK, CHEATS2.BAK, CHEATS3.BAK, ... not in dir -- an earlier
    /// set-aside is never replaced.</summary>
    public static string BakNameFor(string dir)
    {
        for (int n = 1; ; n++)
        {
            string name = n == 1 ? BakName : $"CHEATS{n}.BAK";
            if (!File.Exists(Path.Combine(dir, name)) && !Directory.Exists(Path.Combine(dir, name))) return name;
        }
    }

    /// <summary>The effective records: the base, then each good tail entry (the last one for a key wins).</summary>
    public static Dictionary<string, CheatRecord> Read(byte[] data)
    {
        var recs = ReadBase(data);
        foreach (var (k, r) in ReadTail(data))
            if (r == null) recs.Remove(k); else recs[k] = r;
        return recs;
    }

    /// <summary>tail_entry: one appended entry, as the console's editors write it (no cheats: the record removed).</summary>
    public static byte[] TailEntry(string key, CheatRecord? r)
    {
        byte[] blob = r != null && r.Cheats.Count > 0 ? EncodeRecord(r) : [];
        var e = new byte[TailHdr + blob.Length];
        TailMagic.CopyTo(e, 0);
        CommonHeader.KeyBytes(key).CopyTo(e, 4);
        Be.Put32(e, 20, (uint)blob.Length);
        Be.Put32(e, 24, CommonHeader.Crc32(blob));
        blob.CopyTo(e, TailHdr);
        return e;
    }

    /// <summary>Each key's "cheats on" count; an unreadable file is no cheats (the menu refuses it too).</summary>
    public static Dictionary<string, int> OnCounts(byte[]? data)
    {
        if (data == null) return [];
        try { return Read(data).ToDictionary(kv => kv.Key, kv => kv.Value.OnCount); }
        catch (Exception e) when (e is FormatException or ArgumentException) { return []; }
    }

    /// <summary>A Kai cheat's identity in its record: (name, how many earlier Kai cheats share it), the name compared
    /// without case (0.2's data recased 0.1's names); label and user rows have none. cheatpak.py _ident.</summary>
    static List<(string, int)?> Ident(List<Cheat> cheats)
    {
        var seen = new Dictionary<string, int>();
        var outl = new List<(string, int)?>();
        foreach (var c in cheats)
        {
            if ((c.Flags & (CHeader | CUser | CReq)) != 0) { outl.Add(null); continue; }   // a required row: nothing carried
            string name = c.Name.ToUpperInvariant();
            int n = seen.GetValueOrDefault(name);
            seen[name] = n + 1;
            outl.Add((name, n));
        }
        return outl;
    }

    static string CodeLines(Cheat c) => string.Join(",", c.Codes.Select(x => $"{x.Addr:X8}:{x.Value:X4}:{x.Cmd:X2}"));
    static string CodesId(Cheat c) => c.Name + "\0" + CodeLines(c);

    /// <summary>merge_record: new's data with old's choices (each Kai cheat's on/off by identity), then old's user
    /// cheats not already there. Returns (record, fitted); over the limits, old comes back unchanged.</summary>
    public static (CheatRecord Record, bool Fitted) MergeRecord(CheatRecord old, CheatRecord nw)
    {
        var oldOn = new Dictionary<(string, int), bool>();
        // a renamed cheat ("INFINITE ENERGY" -> "Unl Energy") is still the same cheat when its code lines are the same
        var oldCodes = new Dictionary<string, bool>();
        var oldAmt = new Dictionary<string, int>();                     // a ticked variant's amount, by its codes
        foreach (var (i, c) in Ident(old.Cheats).Zip(old.Cheats))
        {
            if (i is not { } id) continue;
            oldOn[id] = (c.Flags & COn) != 0;
            if (c.Codes.Count == 0) continue;
            // each code set the card had and whether it ran: a variant cheat's each variant with its own tick (never
            // its template, which is only the first variant's)
            if (c.Variants != null)
                for (int k = 0; k < c.Variants.Count; k++)
                {
                    string l = Lines(VarCodes(c, k));
                    oldCodes[l] = (oldCodes.TryGetValue(l, out bool was) && was) || c.Variants[k].On;
                    if (c.Variants[k].On && c.HasAmounts && c.Variants[k].Amount != 0) oldAmt[l] = c.Variants[k].Amount;
                }
            else
            {
                string l = CodeLines(c);
                oldCodes[l] = (oldCodes.TryGetValue(l, out bool was) && was) || (c.Flags & COn) != 0;
            }
        }
        var oldVar = new Dictionary<(string, int), Cheat>();
        foreach (var (i, c) in Ident(old.Cheats).Zip(old.Cheats))
            if (i is { } id && c.Variants != null) oldVar[id] = c;
        var cheats = new List<Cheat>();
        foreach (var (i, c) in Ident(nw.Cheats).Zip(nw.Cheats))
        {
            byte f = c.Flags;
            if (c.Variants != null)
            {
                var ticks = CarryTicks(c, i is { } vid && oldVar.TryGetValue(vid, out var ov) ? ov : null, oldCodes);
                var nc = c with { Codes = [.. c.Codes], Variants = [.. c.Variants] };
                if (ticks != null)
                    nc = nc with { Variants = [.. nc.Variants!.Select((v, k) => v with { On = ticks[k] })],
                                   Flags = ticks.Any(t => t) ? (byte)(f | COn) : (byte)(f & ~COn) };
                if (nc.HasAmounts)                     // the amount goes with the tick (by the same codes)
                    nc = nc with { Variants = [.. nc.Variants!.Select((v, k) => v with
                        { Amount = v.On && oldAmt.TryGetValue(Lines(VarCodes(nc, k)), out int a) ? a : 0 })] };
                cheats.Add(nc);
                continue;
            }
            if (i is { } id && (oldOn.TryGetValue(id, out bool on) || (c.Codes.Count > 0 && oldCodes.TryGetValue(CodeLines(c), out on))))
                f = on ? (byte)(f | COn) : (byte)(f & ~COn);
            cheats.Add(new Cheat(c.Name, f, [.. c.Codes]));
        }
        var have = cheats.Where(c => (c.Flags & CUser) != 0).Select(CodesId).ToHashSet();
        cheats.AddRange(old.Cheats.Where(c => (c.Flags & CUser) != 0 && !have.Contains(CodesId(c))).Select(c => new Cheat(c.Name, c.Flags, [.. c.Codes])));
        if (cheats.Count > MaxCheats || cheats.Sum(c => c.Codes.Count) > MaxCodes) return (old, false);
        var m = nw with { Cheats = cheats };
        try { EncodeRecord(m); }                                        // and its bytes (MaxRec, the pool)
        catch (FormatException) { return (old, false); }
        return (m, true);
    }

    static HashSet<string> Armed(CheatRecord r)
    {
        var o = new HashSet<string>();
        foreach (var c in r.Cheats)
            if (c.Variants != null) { for (int k = 0; k < c.Variants.Count; k++) if (c.Variants[k].On) o.Add(Lines(VarCodes(c, k))); }
            else if ((c.Flags & COn) != 0 && (c.Flags & CReq) == 0) o.Add(CodeLines(c));
        if (o.Count > 0)                                // a required row runs with any other cheat (chkai.c)
            foreach (var c in r.Cheats.Where(c => (c.Flags & CReq) != 0)) o.Add(CodeLines(c));
        return o;
    }

    static string Lines(IEnumerable<(uint Addr, ushort Value, byte Cmd)> cs) => string.Join(",", cs.Select(x => $"{x.Addr:X8}:{x.Value:X4}:{x.Cmd:X2}"));

    /// <summary>cheatpak.py narrowed: the card's on cheats (their code sets) that the merged record still has but no
    /// longer arms -- 0 when every choice carried.</summary>
    public static int Narrowed(CheatRecord old, CheatRecord merged)
    {
        var user = old.Cheats.Where(c => (c.Flags & CUser) != 0).Select(CodeLines).ToHashSet();
        var have = new HashSet<string>();
        foreach (var c in merged.Cheats)
            if (c.Variants != null) for (int k = 0; k < c.Variants.Count; k++) have.Add(Lines(VarCodes(c, k)));
            else have.Add(CodeLines(c));
        var now = Armed(merged);
        return Armed(old).Count(x => !user.Contains(x) && have.Contains(x) && !now.Contains(x));
    }

    /// <summary>cheatpak.py _carry_ticks: each variant of the shipped variant cheat n ticked when the card had those very
    /// codes on -- in the same variant cheat (o) or as a cheat of their own -- and, from o, by a ticked variant's label
    /// when its codes changed (labels may repeat: codes first). Null: nothing on the card says.</summary>
    static List<bool>? CarryTicks(Cheat n, Cheat? o, Dictionary<string, bool> oldCodes)
    {
        var mat = Enumerable.Range(0, n.Variants!.Count).Select(k => Lines(VarCodes(n, k))).ToList();
        if (o == null && !mat.Any(oldCodes.ContainsKey)) return null;
        var ticks = mat.Select(m => oldCodes.TryGetValue(m, out bool on) && on).ToList();
        if (o != null)
        {
            var shipped = mat.ToHashSet();
            for (int k0 = 0; k0 < o.Variants!.Count; k0++)
            {
                var ov = o.Variants[k0];
                if (!ov.On || ov.Label == null || shipped.Contains(Lines(VarCodes(o, k0)))) continue;
                int k = Enumerable.Range(0, n.Variants.Count).FirstOrDefault(j => n.Variants[j].Label == ov.Label && !ticks[j], -1);
                if (k >= 0) ticks[k] = true;
            }
        }
        return ticks;
    }

    static bool SameRecords(Dictionary<string, CheatRecord> a, Dictionary<string, CheatRecord> b) =>
        a.Count == b.Count && a.All(kv => b.TryGetValue(kv.Key, out var o) && EncodeRecord(o).AsSpan().SequenceEqual(EncodeRecord(kv.Value)));

    /// <summary>SPEC §5.15's update rule. old = the card's copy (null when none), nw = the shipped file. A key in both:
    /// MergeRecord. A key only on the card: kept as it is (its own master fields too). A card record that does not read
    /// is reported (Unreadable) and not used, every other one still merged; an old whose header or index does not read
    /// is reported (OldError) and not used at all. Merging again with the same shipped file changes nothing.</summary>
    public static (byte[] Data, CheatMergeReport Report) Merge(byte[]? old, byte[] nw, uint date = PakDate)
    {
        var newRecs = Read(nw);
        if (old == null) return (nw, new CheatMergeReport(0, 0, [], null));
        Dictionary<string, CheatRecord> oldRecs;
        List<string> unreadable;
        try { (oldRecs, unreadable) = ReadSalvage(old); }
        catch (Exception e) when (e is FormatException or ArgumentException) { return (nw, new CheatMergeReport(0, 0, [], e.Message)); }
        var outd = new Dictionary<string, CheatRecord>(newRecs);
        int merged = 0, cardOnly = 0, narrowed = 0;
        var unfitted = new List<string>();
        foreach (var (k, o) in oldRecs)
        {
            if (outd.TryGetValue(k, out var n))
            {
                var (rec, fitted) = MergeRecord(o, n);
                outd[k] = rec;
                merged++;
                narrowed += Narrowed(o, rec);
                if (!fitted) unfitted.Add(k);
            }
            else { outd[k] = o; cardOnly++; }
        }
        var rep = new CheatMergeReport(merged, cardOnly, unfitted, null, narrowed, unreadable);
        return SameRecords(outd, newRecs) ? (nw, rep) : (Write(outd, date), rep);
    }

    /// <summary>sdwrite.h's recovery rule: CHEATS.PAK wins whenever it exists; absent, CHEATS.PAK.NEW is the latest.</summary>
    public static byte[]? ReadCardCopy(string vibemenuDir)
    {
        foreach (var n in new[] { Name, NewName })
        {
            string p = Path.Combine(vibemenuDir, n);
            if (File.Exists(p)) return File.ReadAllBytes(p);
        }
        return null;
    }
}
