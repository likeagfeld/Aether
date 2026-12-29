// Aether Card Manager, GPL-3.0-or-later.
// CheatPak: cheats with variants, such as "Player 1 is ...", and the block that holds them at the end of a record.
using System.Text;

namespace VibeMenuCardManager.Core.Formats;

public static partial class CheatPak
{
    /// <summary>The codes of variant `k`.</summary>
    public static List<(uint Addr, ushort Value, byte Cmd)> VarCodes(Cheat c, int k) =>
        [.. c.Variants![k].Fields.Zip(c.Codes, (f, x) => (f.Addr, f.Value, x.Cmd))];

    /// <summary>Ticks or clears variant `k`; the cheat is on while any is ticked.</summary>
    public static Cheat Tick(Cheat c, int k, bool on)
    {
        if (c.Variants == null || k < 0 || k >= c.Variants.Count) throw new ArgumentException($"cheat '{c.Name}': no variant {k}");
        var variants = c.Variants.Select((v, j) => j == k ? v with { On = on } : v).ToList();
        return c with { Variants = variants, Flags = variants.Any(v => v.On) ? (byte)(c.Flags | COn) : (byte)(c.Flags & ~COn), Codes = [.. c.Codes] };
    }

    /// <summary>The codes a launch uses: those of every ticked variant, in order.</summary>
    public static List<(uint Addr, ushort Value, byte Cmd)> ArmedCodes(Cheat c) =>
        c.Variants != null ? [.. Enumerable.Range(0, c.Variants.Count).Where(k => c.Variants[k].On)
                                  .SelectMany(k => c.HasAmounts ? [(VarCodes(c, k)[0].Addr, AmountValue(c, k), c.Codes[0].Cmd)] : VarCodes(c, k))]
            : (c.Flags & COn) != 0 ? [.. c.Codes] : [];

    /// <summary>The amounts to choose from; 0 is the source's own value.</summary>
    public static readonly int[] Amounts = [0, 1, 10, 50, 99];
    public const byte KAmounts = 0x01;

    /// <summary>True when a cheat can have amounts: one code a variant, of type 01 or 03.</summary>
    public static bool AmountOk(Cheat c) => c.Variants != null && c.Codes.Count == 1 && c.Codes[0].Cmd is 0x01 or 0x03;

    /// <summary>The value a variant writes, cut to its code's size.</summary>
    public static ushort AmountValue(Cheat c, int k)
    {
        ushort v = c.Variants![k].Fields[0].Value;
        int amount = c.HasAmounts ? c.Variants[k].Amount : 0;
        return amount == 0 ? v : (ushort)Math.Min(Amounts[amount], c.Codes[0].Cmd == 0x03 ? 0xFF : 0xFFFF);
    }

    /// <summary>For each code, which parts of it differ between the variants: VA16 or VA32, and VVal.</summary>
    static List<byte> Masks(Cheat c)
    {
        var masks = new List<byte>();
        for (int j = 0; j < c.Codes.Count; j++)
        {
            var addresses = c.Variants!.Select(v => v.Fields[j].Addr).Distinct().ToList();
            int values = c.Variants!.Select(v => v.Fields[j].Value).Distinct().Count();
            byte mask = 0;
            if (addresses.Count > 1) mask |= addresses.Select(x => x >> 16).Distinct().Count() == 1 ? VA16 : VA32;
            if (values > 1) mask |= VVal;
            masks.Add(mask);
        }
        return masks;
    }

    /// <summary>The block with the names and values of all variants, at the end of a record.</summary>
    static byte[] EncodePool(List<Cheat> cheats)
    {
        var labels = new List<string>();
        foreach (var c in cheats.Where(c => c.Variants != null))
            foreach (var v in c.Variants!)
                if (v.Label != null && !labels.Contains(v.Label)) labels.Add(v.Label);
        if (labels.Count > 0xFFFE) throw new FormatException($"{labels.Count} variant labels");
        var pool = new List<byte> { (byte)(labels.Count >> 8), (byte)labels.Count };
        foreach (var label in labels)
        {
            var ascii = Encoding.ASCII.GetBytes(label);
            if (ascii.Length is < 1 or > MaxName || !Printable(ascii) || Encoding.ASCII.GetString(ascii) != label)
                throw new FormatException($"variant label '{label}': 1-{MaxName} printable ASCII bytes");
            pool.Add((byte)ascii.Length); pool.AddRange(ascii);
        }
        foreach (var c in cheats.Where(c => c.Variants != null)) AddVariants(pool, c, labels);
        return [.. pool];
    }

    /// <summary>One cheat in that block: the number of variants, the flags, the masks, the ticks, the amounts, then every
    /// variant's label and the parts of its codes that differ.</summary>
    static void AddVariants(List<byte> pool, Cheat c, List<string> labels)
    {
        int n = c.Variants!.Count;
        if (n is < 2 or > MaxVariants) throw new FormatException($"cheat '{c.Name}': {n} variants");
        if (c.Variants.Any(v => v.Fields.Count != c.Codes.Count)) throw new FormatException($"cheat '{c.Name}': a variant with another code count");
        if (!c.Codes.Select(x => (x.Addr, x.Value)).SequenceEqual(c.Variants[0].Fields)) throw new FormatException($"cheat '{c.Name}': its codes are not its first variant's");
        if (((c.Flags & COn) != 0) != c.Variants.Any(v => v.On)) throw new FormatException($"cheat '{c.Name}': on is not 'a variant ticked'");
        var masks = Masks(c);
        if (c.HasAmounts && (!AmountOk(c) || c.Variants.Any(v => v.Amount < 0 || v.Amount >= Amounts.Length)))
            throw new FormatException($"cheat '{c.Name}': amounts");
        pool.Add((byte)n); pool.Add(c.HasAmounts ? KAmounts : (byte)0); pool.AddRange(masks);
        var ticks = new byte[(n + 7) / 8];
        for (int k = 0; k < n; k++) if (c.Variants[k].On) ticks[k >> 3] |= (byte)(1 << (k & 7));
        pool.AddRange(ticks);
        if (c.HasAmounts)
        {
            var amounts = new byte[(n + 1) / 2];
            for (int k = 0; k < n; k++) amounts[k >> 1] |= (byte)(c.Variants[k].Amount << (4 * (k & 1)));
            pool.AddRange(amounts);
        }
        bool wide = labels.Count > 255;
        foreach (var v in c.Variants)
        {
            int label = v.Label == null ? (wide ? 0xFFFF : 0xFF) : labels.IndexOf(v.Label);
            if (wide) { pool.Add((byte)(label >> 8)); pool.Add((byte)label); } else pool.Add((byte)label);
            for (int j = 0; j < masks.Count; j++)
            {
                var (address, value) = v.Fields[j];
                if ((masks[j] & VA16) != 0) { pool.Add((byte)(address >> 8)); pool.Add((byte)address); }
                else if ((masks[j] & VA32) != 0) { pool.Add((byte)(address >> 24)); pool.Add((byte)(address >> 16)); pool.Add((byte)(address >> 8)); pool.Add((byte)address); }
                if ((masks[j] & VVal) != 0) { pool.Add((byte)(value >> 8)); pool.Add((byte)value); }
            }
        }
    }

    /// <summary>Reads that block into the cheats. `legacy` is an older layout without the byte for amounts: some cards
    /// still have it, but it is never written.</summary>
    static void DecodePool(ReadOnlySpan<byte> pool, List<Cheat> cheats, bool legacy = false)
    {
        int at = 2, labelCount = Be.Get16(pool, 0);
        var labels = new List<string>();
        for (int k = 0; k < labelCount; k++)
        {
            if (at >= pool.Length) throw new FormatException("variant label");
            int length = pool[at];
            if (length is < 1 or > MaxName || at + 1 + length > pool.Length || !Printable(pool.Slice(at + 1, length))) throw new FormatException("variant label");
            labels.Add(Encoding.ASCII.GetString(pool.Slice(at + 1, length)));
            at += 1 + length;
        }
        for (int i = 0; i < cheats.Count; i++)
            if ((cheats[i].Flags & CVar) != 0) cheats[i] = ReadVariants(pool, ref at, cheats[i], labels, legacy);
        if (at != pool.Length) throw new FormatException("variants pool length");
    }

    static Cheat ReadVariants(ReadOnlySpan<byte> pool, ref int at, Cheat c, List<string> labels, bool legacy)
    {
        int head = legacy ? 1 : 2;
        if (at + head + c.Codes.Count > pool.Length) throw new FormatException("variant cheat");
        int n = pool[at], kind = legacy ? 0 : pool[at + 1];
        var masks = pool.Slice(at + head, c.Codes.Count).ToArray();
        at += head + c.Codes.Count;
        if (n < 2 || masks.Any(m => (m & ~7) != 0 || (m & 3) == 3) || (kind & ~KAmounts) != 0) throw new FormatException("variant cheat");
        bool hasAmounts = (kind & KAmounts) != 0;
        if (hasAmounts && (c.Codes.Count != 1 || c.Codes[0].Cmd is not (0x01 or 0x03))) throw new FormatException("variant amounts on a cheat that cannot have them");
        var ticks = ReadTicks(pool, ref at, n);
        if (((c.Flags & COn) != 0) != ticks.Any(x => x != 0)) throw new FormatException("variant cheat: on is not 'a variant ticked'");
        var amounts = hasAmounts ? ReadAmounts(pool, ref at, n) : new int[n];
        bool wide = labels.Count > 255;
        int noLabel = wide ? 0xFFFF : 0xFF;
        var variants = new List<CheatVariant>();
        for (int v = 0; v < n; v++)
        {
            if (at + (wide ? 2 : 1) > pool.Length) throw new FormatException("variants pool length");
            int label = wide ? Be.Get16(pool, at) : pool[at];
            at += wide ? 2 : 1;
            if (label != noLabel && label >= labels.Count) throw new FormatException("variant label index");
            var fields = new List<(uint, ushort)>();
            for (int j = 0; j < masks.Length; j++)
            {
                var (address, value, _) = c.Codes[j];
                if ((masks[j] & VA16) != 0) { address = (address & 0xFFFF0000u) | Be.Get16(pool, at); at += 2; }
                else if ((masks[j] & VA32) != 0) { address = Be.Get32(pool, at); at += 4; }
                if ((masks[j] & VVal) != 0) { value = Be.Get16(pool, at); at += 2; }
                fields.Add((address, value));
            }
            variants.Add(new CheatVariant(label == noLabel ? null : labels[label], fields, ((ticks[v >> 3] >> (v & 7)) & 1) != 0, amounts[v]));
        }
        if (!c.Codes.Select(x => (x.Addr, x.Value)).SequenceEqual(variants[0].Fields)) throw new FormatException("variant cheat: its codes are not its first variant's");
        return c with { Variants = variants, HasAmounts = hasAmounts };
    }

    /// <summary>One bit a variant; the bits after the last one must be zero.</summary>
    static byte[] ReadTicks(ReadOnlySpan<byte> pool, ref int at, int n)
    {
        int size = (n + 7) / 8;
        if (at + size > pool.Length) throw new FormatException("variant ticks");
        var ticks = pool.Slice(at, size).ToArray();
        at += size;
        if ((n & 7) != 0 && (ticks[^1] >> (n & 7)) != 0) throw new FormatException("variant ticks");
        return ticks;
    }

    /// <summary>Four bits a variant, an index into Amounts.</summary>
    static int[] ReadAmounts(ReadOnlySpan<byte> pool, ref int at, int n)
    {
        int size = (n + 1) / 2;
        if (at + size > pool.Length) throw new FormatException("variant amounts");
        var amounts = new int[n];
        for (int k = 0; k < n; k++) amounts[k] = (pool[at + (k >> 1)] >> (4 * (k & 1))) & 15;
        if ((n & 1) != 0 && (pool[at + size - 1] >> 4) != 0) throw new FormatException("variant amounts");
        if (amounts.Any(a => a >= Amounts.Length)) throw new FormatException("variant amount");
        at += size;
        return amounts;
    }
}
