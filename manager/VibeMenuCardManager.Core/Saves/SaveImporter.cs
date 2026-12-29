// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsbak.c (BSD-3-Clause); its functions keep their names here.
// Copies saves from Pseudo Saturn Kai and Satiator Rings. Must do exactly what the console does (manager/golden); never
// changes the originals.
namespace VibeMenuCardManager.Core.Saves;

public static class SaveImporter
{
    public const string KaiRoot = "/SAVES/BRAM";
    public const string KaiLatest = "/SAVES/LATEST";          // OM_PGS_KAI_LATEST: Kai's saves that belong to no game
    public const string RingsRoot = "/satiator-saves";
    public const string Saves = "/aether/SAVES";
    public const string ImportTxt = "/aether/SAVES/IMPORT.TXT";
    public const string General = "SAVES/_GENERAL";           // OM_PGS_GENERAL
    const string GenlistPath = "/aether/SAVES/GENLIST.TXT"; // OM_PGS_GENLIST
    const string QuarImport = "/aether/SAVES/_QUARANTINE/IMPORT/";

    // pgsrun.h / pgsplan.h / pgsbak.c limits
    const long Rec = BupFile.Hdr + 32768 + 4;        // OM_PGS_REC: one .BUP of a whole 32 KB record + read slack
    const int Ents = 256;                            // OM_PGS_ENTS: a source slot's .BUP files
    const int EName = 96;                            // OM_PGS_ENAME
    const int FName = 20;                            // OM_PGS_FNAME: "<11>~9.BUP" + NUL
    const int NameW = 24;                             // NAMEW: a folder name in the name lists
    const int DMax = 256;                            // DMAX: a destination or quarantine folder's files
    const int SrcMax = 12;                           // SRC_MAX
    const int NKa = 384, NRb = 192, NRc = 192, NVv = 256;
    const string Cart = "CART";                      // OM_PGS_CART (pgsbak.h)
    const int SkipCap = 4096;                        // sizeof s_skip
    const int BlCap = 48;                             // bl_t's n[48]
    const int GimpMax = 128;                          // GIMP_MAX
    static readonly int[] HighOrder = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0];   // place_high's order[10]
    const int HsSrcInDir = 1, HsDirInSrc = 2;

    sealed class Names { public readonly List<string> V = []; public int Cap; public int Over; }

    sealed class Src { public required string Path; public bool Kai; }

    sealed class Ent
    {
        public required string Name;
        public required int Tag;                     // 1 + the source's index
        public long Size;
        public byte[] Hdr = new byte[BupFile.Hdr];
        public int Win;                              // 0 left out, 1 for the internal memory, 2 for a cartridge only
    }

    sealed class Fold
    {
        public readonly List<string> File = [];      // "" stands for a name that is too long, so never one of ours
        public readonly List<byte[]?> Rec = [];      // the record's name, 12 bytes padded with NULs; null when unknown
        public bool Scanned, Over;
    }

    sealed class Ctx
    {
        public required CardFs Fs;
        public required ImportResult R;
        public Action<string>? Say;
        public Names Ka = new() { Cap = NKa }, Rb = new() { Cap = NRb }, Rc = new() { Cap = NRc }, Vv = new() { Cap = NVv };
        public Fold Dst = new(), Q = new(), Alt = new();
        public bool ReversePrefer;                    // tests only: turns the rule for duplicates around
        public IReadOnlySet<string>? Picked;          // the games to import (ImportScan's keys); null means all
        public CancellationToken Cancel;
        // the lines of IMPORT.TXT that name what was skipped
        public readonly List<byte> SkipBuf = [];
        public int SkipMore;
        // the versions copied into _GENERAL, for GENLIST.TXT's "I" line
        public readonly List<uint> Gimp = [];
        public bool GenImp;
    }

    /// <summary>Runs the import on a card that has /aether, and writes IMPORT.TXT last. When it stops halfway, run it
    /// again: it goes on where it was.
    /// <param name="cancel">Looked at between files, so every file on the card stays whole.</param>
    /// <param name="picked">The games to import (ImportScan's keys); null means all.</param></summary>
    public static ImportResult Run(CardFs fs, Action<string>? progress = null, CancellationToken cancel = default,
                                   IReadOnlySet<string>? picked = null) =>
        Run(fs, progress, reversePrefer: false, cancel, picked);

    /// <summary>The same with the rule for duplicates turned around, for a test.</summary>
    internal static ImportResult Run(CardFs fs, Action<string>? progress, bool reversePrefer, CancellationToken cancel = default,
                                     IReadOnlySet<string>? picked = null)
    {
        var r = new ImportResult();
        var c = new Ctx { Fs = fs, R = r, Say = progress, ReversePrefer = reversePrefer, Cancel = cancel, Picked = picked };
        try
        {
            if (fs.Absent("/aether") || (File.GetAttributes(fs.Host("/aether")) & FileAttributes.Directory) == 0)
                throw new ImportStoppedException("not an Aether card: /aether is missing (install Aether first)", r);
            fs.Verify();                                  // at the start: still the card the player confirmed
            ImportAll(c);
            fs.Verify();                                  // and before IMPORT.TXT
            fs.MkDir(Saves);
            fs.WriteReplace(ImportTxt, ImportTxtBytes(c));
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)   // also for a read-only card or a file in use
        {
            throw new ImportStoppedException("IMPORT STOPPED: " + e.Message, r, e);
        }
        return r;
    }

    /// <summary>The first line, the skipped saves, and "skipped-more N" for those that did not fit.</summary>
    static byte[] ImportTxtBytes(Ctx c)
    {
        var o = new List<byte>(System.Text.Encoding.ASCII.GetBytes(c.R.ImportTxtLine()));
        o.AddRange(c.SkipBuf);
        if (c.SkipMore > 0) o.AddRange(System.Text.Encoding.ASCII.GetBytes("skipped-more " + c.SkipMore.ToString(Inv) + "\n"));
        return o.ToArray();
    }

    static void AddDir(Names l, CardFs.Entry e)
    {
        if (!e.IsDir) return;
        if (e.NameBytes >= NameW || l.V.Count >= l.Cap) { l.Over++; return; }
        l.V.Add(e.Name);
    }

    static string ProductOf(string f)
    {
        string? o = ImportFolders.VibeFolder(f);
        if (o == null) return "";
        int b = o.IndexOf('[');
        return b >= 0 ? o[..b] : o;
    }

    /// <summary>Counts a skipped save and names it for IMPORT.TXT while the 4,096 bytes last.</summary>
    static void SkipLine(Ctx c, string why, string path, int n)
    {
        c.R.Skipped += n;
        int a = System.Text.Encoding.UTF8.GetByteCount(why), b = System.Text.Encoding.UTF8.GetByteCount(path);
        if (c.SkipBuf.Count + a + b + 24 >= SkipCap) { c.SkipMore += n; return; }
        string line = "skipped " + why + " " + path + (n != 1 ? " x" + n.ToString(Inv) : "") + "\n";
        c.SkipBuf.AddRange(System.Text.Encoding.UTF8.GetBytes(line));
    }

    static void SkipFile(Ctx c, string path, string why) => SkipLine(c, why, path, 1);

    /// <summary>Skips every save in a folder and, with `deep`, one level below it.</summary>
    static void SkipTree(Ctx c, string dir, string why, bool deep)
    {
        var subs = new List<string>();
        int more = 0;
        foreach (var e in c.Fs.List(dir))
        {
            if (e.IsDir)
            {
                if (e.NameBytes < NameW && subs.Count < 16) subs.Add(e.Name);
                else more++;
                continue;
            }
            if (!IsBup(e.Name)) continue;
            SkipFile(c, Jp(dir, e.Name), why);
        }
        if (more > 0) SkipLine(c, "too-many-folders", dir, more);
        if (deep) foreach (var s in subs) SkipTree(c, Jp(dir, s), why, false);
    }

    static void ImportAll(Ctx c)
    {
        var r = c.R;
        c.Say?.Invoke("SAVES: READING KAI/RINGS FOLDERS");
        foreach (var e in c.Fs.List(KaiRoot)) AddDir(c.Ka, e);
        var ka = new List<string>();                  // Kai cleans its folder names, so any other name is not its own
        foreach (var n in c.Ka.V)
            if (ImportFolders.VibeFolder(n) is string f && f == n) ka.Add(n);
            else SkipTree(c, Jp(KaiRoot, n), n[0] == '_' ? "general-set-backup" : "not-a-game-folder", true);
        c.Ka.V.Clear(); c.Ka.V.AddRange(ka);

        foreach (var e in c.Fs.List(RingsRoot)) AddDir(c.Rb, e);
        var rb = new List<string>();
        foreach (var n in c.Rb.V)
        {
            int slot = ImportFolders.RingsSlot(n);
            if (slot != 0)
            {
                if (slot <= 19)                        // a slot's game folders; 10 to 19 are placed by PlaceHigh
                {
                    var t = new Names { Cap = NVv };     // a slot's game folders
                    string sp = Jp(RingsRoot, n);
                    foreach (var e in c.Fs.List(sp)) AddDir(t, e);
                    if (t.Over > 0) SkipLine(c, "too-many-folders", sp, t.Over);
                    foreach (var g in t.V)
                    {
                        string? f = ImportFolders.VibeFolder(g);
                        if (f == null || f.Contains('[') || c.Rc.V.Count >= c.Rc.Cap ||
                            System.Text.Encoding.UTF8.GetByteCount(g) > NameW - 2)
                        { SkipTree(c, Jp(sp, g), "not-a-game-folder", true); continue; }
                        c.Rc.V.Add((char)('0' + slot) + g);
                    }
                }
                else SkipTree(c, Jp(RingsRoot, n), "no-such-slot", true);   // no such slot in Rings
                continue;
            }
            string? ff = ImportFolders.VibeFolder(n);
            if (ff == null || ff.Contains('['))
            { SkipTree(c, Jp(RingsRoot, n), n[0] == '_' ? "general-set-backup" : "not-a-game-folder", true); continue; }
            rb.Add(n);
        }
        c.Rb.V.Clear(); c.Rb.V.AddRange(rb);

        foreach (var e in c.Fs.List(Saves)) AddDir(c.Vv, e);
        if (c.Ka.Over > 0) SkipLine(c, "too-many-folders", KaiRoot, c.Ka.Over);
        if (c.Rb.Over + c.Rc.Over > 0) SkipLine(c, "too-many-folders", RingsRoot, c.Rb.Over + c.Rc.Over);
        // Too many folders in Aether are not counted as skipped: nothing is lost by one that is not seen.

        // a game the player did not pick is not copied
        for (int i = 0; i < c.Ka.V.Count; i++) { var d = ProductOf(c.Ka.V[i]); if (d != "" && FirstOf(c, d, 0, i) && Picked(c, d)) ImportProduct(c, d); }
        for (int i = 0; i < c.Rb.V.Count; i++) { var d = ProductOf(c.Rb.V[i]); if (d != "" && FirstOf(c, d, 1, i) && Picked(c, d)) ImportProduct(c, d); }
        for (int i = 0; i < c.Rc.V.Count; i++) { var d = ProductOf(c.Rc.V[i][1..]); if (d != "" && FirstOf(c, d, 2, i) && Picked(c, d)) ImportProduct(c, d); }

        {   // Kai's saves that belong to no game go into _GENERAL, by copying only
            // The other folders in SAVES are copies of whole memories and are never read.
            c.Say?.Invoke("SAVES: KAI'S LATEST SAVES");
            c.Gimp.Clear();
            c.GenImp = true;
            if (Picked(c, ImportScan.General)) MergeSlot(c, General, 0, [new Src { Path = KaiLatest, Kai = true }]);
            c.GenImp = false;
            if (c.Gimp.Count > 0) GenlistAdd(c);
        }
    }

    static bool Picked(Ctx c, string key) => c.Picked == null || c.Picked.Contains(key);

    /// <summary>True when no earlier source has this product.</summary>
    static bool FirstOf(Ctx c, string p, int listI, int idx)
    {
        for (int i = 0; i < c.Ka.V.Count && (listI > 0 || i < idx); i++) if (ProductOf(c.Ka.V[i]) == p) return false;
        if (listI == 0) return true;
        for (int i = 0; i < c.Rb.V.Count && (listI > 1 || i < idx); i++) if (ProductOf(c.Rb.V[i]) == p) return false;
        if (listI == 1) return true;
        for (int i = 0; i < c.Rc.V.Count && i < idx; i++) if (ProductOf(c.Rc.V[i][1..]) == p) return false;
        return true;
    }

    static string SlotSub(string p, int slot) => slot > 0 ? p + "/0" + slot.ToString(Inv) : p;

    /// <summary>Copies one product's saves into every folder Aether reads for it. When Aether already uses a folder without
    /// areas, never make one with areas: that would change which saves a launch uses.</summary>
    static void ImportProduct(Ctx c, string P)
    {
        var dl = new List<(string Name, List<int> Kr)>();   // the destinations, each with Kai's folders for it
        int kaiPo = -1, ringsPo = -1;
        int rcmask = 0;                               // Rings' slots 1 to 19 that have this product, as bits
        bool vvPo = c.Vv.V.Contains(P);               // Aether's own folder without areas
        foreach (var v in c.Vv.V)                     // Aether's own folders with areas are destinations
        {
            if (ProductOf(v) != P || !v.Contains('[') || ImportFolders.VibeFolder(v) != v) continue;
            if (dl.Count < 64) dl.Add((v, []));
        }
        if (vvPo && dl.Count < 64) dl.Add((P, []));
        for (int i = 0; i < c.Ka.V.Count; i++)        // Kai's folders, with and without areas
        {
            string? f = ImportFolders.VibeFolder(c.Ka.V[i]);
            if (f == null) continue;
            if (f == P) { kaiPo = i; continue; }
            if (ProductOf(f) != P) continue;
            int k = dl.FindIndex(x => x.Name == c.Ka.V[i]);
            string to = k >= 0 ? c.Ka.V[i] : vvPo ? P : c.Ka.V[i];   // Aether's folder with these areas, else its one without, else a new one
            k = dl.FindIndex(x => x.Name == to);
            if (k < 0) { if (dl.Count == 64) continue; dl.Add((to, [])); k = dl.Count - 1; }
            if (dl[k].Kr.Count < 8) dl[k].Kr.Add(i);
        }
        for (int i = 0; i < c.Rb.V.Count; i++) if (ProductOf(c.Rb.V[i]) == P && !c.Rb.V[i].Contains('[')) ringsPo = i;
        foreach (var e in c.Rc.V) if (ProductOf(e[1..]) == P) rcmask |= 1 << (e[0] - '0');
        if (dl.Count == 0 && kaiPo < 0 && ringsPo < 0 && rcmask == 0) return;
        if (dl.Count == 0) dl.Add((P, []));           // none yet: the folder without areas

        foreach (var (name, kr) in dl)                // every folder Aether reads for this product
        {
            if (kr.Count == 0 && kaiPo < 0 && ringsPo < 0 && rcmask == 0) continue;   // nothing to copy into it
            string dest = "SAVES/" + name;
            int subs = 0;
            c.Say?.Invoke("IMPORT: " + dest[6..]);
            if (!c.R.Destinations.Contains(dest)) c.R.Destinations.Add(dest);
            for (int slot = 0; slot <= 9; slot++)
            {
                if (slot > 0 && ((subs | rcmask) & (1 << slot)) == 0) continue;
                var src = new List<Src>();
                foreach (int j in kr)
                {
                    if (src.Count >= SrcMax) break;
                    src.Add(new Src { Path = SlotSub(KaiRoot + "/" + c.Ka.V[j], slot), Kai = true });
                }
                if (kaiPo >= 0 && src.Count < SrcMax) src.Add(new Src { Path = SlotSub(KaiRoot + "/" + c.Ka.V[kaiPo], slot), Kai = true });
                if (slot == 0 && ringsPo >= 0 && src.Count < SrcMax) src.Add(new Src { Path = RingsRoot + "/" + c.Rb.V[ringsPo], Kai = false });
                if (slot > 0 && (rcmask & (1 << slot)) != 0)
                    foreach (var e in c.Rc.V)
                    {
                        if (src.Count >= SrcMax) break;
                        if (e[0] - '0' != slot || ProductOf(e[1..]) != P) continue;
                        src.Add(new Src { Path = RingsRoot + "/[SLOT0" + slot.ToString(Inv) + "]/" + e[1..], Kai = false });
                    }
                if (src.Count == 0) continue;
                int got = MergeSlot(c, dest, slot, src);
                if (slot == 0) subs = got;
            }
            // Rings' slots 10 to 19, in order
            for (int hs = 10; hs <= 19; hs++)
                foreach (var e in c.Rc.V)
                {
                    if (e[0] - '0' != hs || ProductOf(e[1..]) != P) continue;
                    var h = new Src { Path = RingsRoot + "/[SLOT" + hs.ToString(Inv) + "]/" + e[1..], Kai = false };
                    PlaceHigh(c, dest, h);
                }
        }
    }

    static bool IsBup(string n) =>
        n.Length > 4 && n[^4] == '.' && (n[^3] | 32) == 'b' && (n[^2] | 32) == 'u' && (n[^1] | 32) == 'p';

    static string Jp(string a, string b) => a + "/" + b;

    /// <summary>True when two records have the same date, size and data.</summary>
    static bool SameRec(Ctx c, string pa, byte[] ha, string pb, byte[] hb)
    {
        uint ds = Be.Get32(ha, 0x2C);
        if (Be.Get32(ha, 0x28) != Be.Get32(hb, 0x28) || ds != Be.Get32(hb, 0x2C)) return false;
        for (long x = 0; x < ds; x += 2048)
        {
            int k = (int)Math.Min(2048, ds - x);
            var a = c.Fs.ReadAt(pa, BupFile.Hdr + x, k);
            var b = c.Fs.ReadAt(pb, BupFile.Hdr + x, k);
            if (!a.AsSpan().SequenceEqual(b)) return false;
        }
        return true;
    }

    /// <summary>Reads the names and records in a folder.</summary>
    static void FoldScan(Ctx c, Fold f, string abs)
    {
        f.File.Clear(); f.Rec.Clear();
        f.Scanned = true; f.Over = false;
        foreach (var e in c.Fs.List(abs))
        {
            if (e.IsDir || !IsBup(e.Name)) continue;
            if (f.File.Count >= DMax) { f.Over = true; continue; }
            f.File.Add(e.NameBytes >= FName ? "" : e.Name);
            f.Rec.Add(null);
        }
        for (int i = 0; i < f.File.Count; i++)
        {
            if (f.File[i] == "") continue;
            byte[] h;
            try { h = c.Fs.ReadAt(Jp(abs, f.File[i]), 0, BupFile.Hdr); }
            catch (ShortReadException) { continue; }
            if (BupFile.TryDecode(h, unchecked((uint)BupFile.Hdr + Be.Get32(h, 0x2C)), out var d) == BupError.None)
            {
                var nm = new byte[12];
                d!.Name.CopyTo(nm, 0);
                f.Rec[i] = nm;
            }
        }
    }

    static int FoldFind(Fold f, byte[] nm, int from = 0)
    {
        for (int k = from; k < f.File.Count; k++) if (f.Rec[k] is byte[] r && r.AsSpan().SequenceEqual(nm)) return k;
        return -1;
    }

    /// <summary>Writes a new file, first as ".IMP"; makes the folder when needed.</summary>
    static void PutNew(Ctx c, Fold f, string abs, byte[] nm, byte[] data)
    {
        if (c.Cancel.IsCancellationRequested) throw new ImportCancelledException(c.R);      // between files, never inside one
        c.Fs.Verify();                                    // before anything of this file reaches the card
        MkDirs(c, abs);
        string fname = SaveNames.FileName(nm, f.File) ?? throw new IOException($"no free file name in {abs}");
        string p = Jp(abs, fname);
        c.Fs.WriteVerifyRename(p + ".IMP", p, data);
        if (f.File.Count < DMax) { f.File.Add(fname); f.Rec.Add(nm); }
    }

    static void MkDirs(Ctx c, string abs)
    {
        for (int i = Card.CardPaths.Root.Length + 1; i <= abs.Length; i++)   // after "/aether/"
            if (i == abs.Length || abs[i] == '/') c.Fs.MkDir(abs[..i]);
    }

    /// <summary>Fills one slot from all sources and returns Kai's slots 1 to 9 it saw, as bits. `alt` 1 puts everything
    /// into the set's ALT folder, 2 only what conflicts.</summary>
    static int MergeSlot(Ctx c, string dest, int slot, List<Src> src, int alt = 0)
    {
        var r = c.R;
        var ents = new List<Ent>();
        int subs = 0, over = 0;
        for (int i = 0; i < src.Count; i++)
            foreach (var e in c.Fs.List(src[i].Path))
            {
                if (e.IsDir)
                {
                    if (e.Name.Length == 2 && e.Name[0] == '0' && e.Name[1] is >= '1' and <= '9') subs |= 1 << (e.Name[1] - '0');
                    continue;
                }
                if (!IsBup(e.Name)) continue;
                if (e.NameBytes >= EName || ents.Count >= Ents) { over++; continue; }
                ents.Add(new Ent { Name = e.Name, Tag = 1 + i, Size = e.Size });
            }
        if (over > 0) SkipLine(c, "too-many-files", src[0].Path, over);
        if (ents.Count == 0) return subs;
        foreach (var e in ents)                        // reserved and unreadable ones drop out
        {
            string p = Jp(src[e.Tag - 1].Path, e.Name);
            byte[] h;
            try { h = c.Fs.ReadAt(p, 0, BupFile.Hdr); }
            catch (ShortReadException) { SkipFile(c, p, "not-a-save"); continue; }
            if (BupFile.TryDecode(h, (uint)e.Size, out var d) != BupError.None) { SkipFile(c, p, "not-a-save"); continue; }
            if (SaveNames.Reserved(PadName(d!.Name))) { SkipFile(c, p, "reserved"); continue; }
            e.Hdr = h;
            // A save over 32 KB is from a cartridge and does not fit the internal memory: it goes into CART, which no launch reads.
            e.Win = e.Size + 4 > Rec ? 2 : 1;
        }
        string dst = "/aether/" + dest, qd = QuarImport + dest[6..];
        if (slot > 0) { dst += "/0" + slot.ToString(Inv); qd += "/0" + slot.ToString(Inv); }
        // Into the current set, which a launch loads, and only under new names: nothing on the card is written over.
        string cur = SaveGen.Cur(c.Fs, dst).Path;
        string confAlt = cur + "/ALT";
        string mergeDst = alt == 1 ? cur + "/ALT" : cur;      // alternates are kept but never loaded
        c.Alt.Scanned = false;
        MergeClass(c, 1, mergeDst, qd, src, ents, alt, confAlt);
        MergeClass(c, 2, dst + "/" + Cart, qd + "/" + Cart, src, ents, 0, "");
        return subs;
    }

    static readonly System.Globalization.CultureInfo Inv = System.Globalization.CultureInfo.InvariantCulture;

    /// <summary>Puts one class of saves (1 internal, 2 cartridge) into dst and the versions not taken into qd.</summary>
    static void MergeClass(Ctx c, int cls, string dst, string qd, List<Src> src, List<Ent> ents, int alt, string confAlt)
    {
        var r = c.R;
        c.Dst.Scanned = c.Q.Scanned = false;
        for (int i = 0; i < ents.Count; i++)          // each record once, at its first file
        {
            if (c.Cancel.IsCancellationRequested) throw new ImportCancelledException(r);
            if (ents[i].Win != cls) continue;
            int k;
            for (k = 0; k < i; k++) if (ents[k].Win == cls && Same11(ents[k], ents[i])) break;
            if (k < i) continue;                      // not its first file
            int best = i;
            for (k = i + 1; k < ents.Count; k++)
                if (ents[k].Win == cls && Same11(ents[k], ents[i]) &&
                    BupFile.Prefer(ents[k].Hdr, ents[k].Name, ents[best].Hdr, ents[best].Name) != c.ReversePrefer)
                    best = k;
            var w = ents[best];
            var nm = new byte[12];                    // the record's name, always 12 bytes
            w.Hdr.AsSpan(0x10, 11).CopyTo(nm);
            string p = Jp(src[w.Tag - 1].Path, w.Name);
            if (!BupFile.NameNorm(nm, nm)) { SkipFile(c, p, "bad-name"); continue; }
            long wlen = BupFile.Hdr + (long)Be.Get32(w.Hdr, 0x2C);
            for (k = i; k < ents.Count; k++)          // the others go to quarantine when they differ
            {
                var l = ents[k];
                if (k == best || l.Win != cls || !Same11(l, w)) continue;
                long llen = BupFile.Hdr + (long)Be.Get32(l.Hdr, 0x2C);
                string q = Jp(src[l.Tag - 1].Path, l.Name);
                if (SameRec(c, p, w.Hdr, q, l.Hdr)) continue;
                if (!c.Q.Scanned) FoldScan(c, c.Q, qd);
                if (c.Q.Over) { SkipFile(c, q, "quarantine-full"); continue; }       // it stays where it is, in its source
                bool same = false;
                for (int qi = FoldFind(c.Q, nm); qi >= 0 && !same; qi = FoldFind(c.Q, nm, qi + 1))
                {
                    string r2 = Jp(qd, c.Q.File[qi]);
                    same = SameRec(c, q, l.Hdr, r2, c.Fs.ReadAt(r2, 0, BupFile.Hdr));
                }
                if (same) continue;
                PutNew(c, c.Q, qd, nm, cls == 2 ? ReadBig(c, q, llen) : ReadWhole(c, q));
                r.Older++;
            }
            if (!c.Dst.Scanned) FoldScan(c, c.Dst, dst);       // now the one that is taken
            if (c.Dst.Over) { SkipFile(c, p, "destination-full"); continue; }       // too many saves there: leave it alone
            {
                bool same = false, any = false;
                for (int qi = FoldFind(c.Dst, nm); qi >= 0 && !same; qi = FoldFind(c.Dst, nm, qi + 1))
                {
                    any = true;
                    string r2 = Jp(dst, c.Dst.File[qi]);
                    same = SameRec(c, p, w.Hdr, r2, c.Fs.ReadAt(r2, 0, BupFile.Hdr));
                }
                if (same) { r.Present++; GimpNote(c, p); continue; }
                if (any && alt == 2)              // a conflict from a high slot is kept in ALT, never dropped
                {
                    if (!c.Alt.Scanned) FoldScan(c, c.Alt, confAlt);
                    bool inAlt = false;
                    for (int qi2 = FoldFind(c.Alt, nm); qi2 >= 0 && !inAlt; qi2 = FoldFind(c.Alt, nm, qi2 + 1))
                    {
                        string r2 = Jp(confAlt, c.Alt.File[qi2]);
                        inAlt = SameRec(c, p, w.Hdr, r2, c.Fs.ReadAt(r2, 0, BupFile.Hdr));
                    }
                    if (inAlt) { r.Present++; continue; }
                    PutNew(c, c.Alt, confAlt, nm, ReadWhole(c, p));
                    r.Alternates++;
                    continue;
                }
                if (any && alt != 1) { r.Conflicts++; continue; }       // never over one of Aether's saves
            }
            if (cls == 2)                             // copied in pieces, as it can be large
            {
                PutNew(c, c.Dst, dst, nm, ReadBig(c, p, wlen));
                r.Cart++;
                continue;
            }
            PutNew(c, c.Dst, dst, nm, ReadWhole(c, p));
            GimpNote(c, p);
            if (alt == 1) r.Alternates++;
            else if (src[w.Tag - 1].Kai) r.Kai++; else r.Rings++;
            if (((r.Kai + r.Rings) & 7) == 0) c.Say?.Invoke("SAVES: COPYING KAI/RINGS SAVES " + (r.Kai + r.Rings).ToString(Inv));
        }
    }

    // Rings has 20 slots, Aether 10. A slot from 10 up goes into the one that has its saves already, else into the lowest
    // empty one, 1 to 9, then 0, else into slot 0's ALT. A game with no saves at all gets it in slot 0, which a launch
    // uses.

    /// <summary>A folder's saves, at most 48. A name that is too long is ""; from the 49th file on, the last place is
    /// overwritten with "", exactly as on the console.</summary>
    static List<string> BlList(Ctx c, string dir)
    {
        var n = new List<string>();
        foreach (var e in c.Fs.List(dir))
        {
            if (e.IsDir || !IsBup(e.Name)) continue;
            if (n.Count < BlCap) n.Add(e.NameBytes < FName ? e.Name : "");
            else n[BlCap - 1] = "";
        }
        return n;
    }

    static byte[]? ReadHeadOrNull(Ctx c, string p)
    {
        try { return c.Fs.ReadAt(p, 0, BupFile.Hdr); }
        catch (IOException) { return null; }
    }

    /// <summary>True when every file of x is in y in the same version. A file of x that cannot be read makes it false; one
    /// of y is passed over.</summary>
    static bool MatchSet(Ctx c, List<string> x, string xd, List<string> y, string yd)
    {
        foreach (var xn in x)
        {
            if (xn == "") return false;
            byte[]? ha = ReadHeadOrNull(c, Jp(xd, xn));
            if (ha == null) return false;
            bool hit = false;
            foreach (var yn in y)
            {
                if (hit) break;
                if (yn == "") continue;
                byte[]? hb = ReadHeadOrNull(c, Jp(yd, yn));
                if (hb == null) continue;
                if (!ha.AsSpan(0x10, 11).SequenceEqual(hb.AsSpan(0x10, 11))) continue;
                hit = SameRec(c, Jp(xd, xn), ha, Jp(yd, yn), hb);
            }
            if (!hit) return false;
        }
        return true;
    }

    /// <summary>How a high slot of Rings fits one of ours: it is ours already when all its saves are here, or when all
    /// saves here are its own (an earlier import was cut off).</summary>
    static (int Flags, int DirCount) HsMatch(Ctx c, string dir, string src)
    {
        var a = BlList(c, src);
        var b = BlList(c, dir);
        int m = 0;
        if (a.Count > 0 && MatchSet(c, a, src, b, dir)) m |= HsSrcInDir;
        if (b.Count > 0 && MatchSet(c, b, dir, a, src)) m |= HsDirInSrc;
        return (m, b.Count);
    }

    static void PlaceHigh(Ctx c, string dest, Src h)
    {
        int empty = -1;
        bool used = false;
        foreach (int slot in HighOrder)               // the slot that has it already, else the first empty one
        {
            string sd = "/aether/" + dest + (slot != 0 ? "/0" + slot.ToString(Inv) : "");
            string cur = SaveGen.Cur(c.Fs, sd).Path;
            var (flags, nd) = HsMatch(c, cur, h.Path);
            if (flags != 0) { MergeSlot(c, dest, slot, [h], 2); return; }
            if (nd == 0 && empty < 0) empty = slot;
            if (nd != 0) used = true;
        }
        if (!used) empty = 0;                         // no saves in any slot: slot 0, which a launch uses
        {
            string cur = SaveGen.Cur(c.Fs, "/aether/" + dest).Path + "/ALT";
            var (flags, _) = HsMatch(c, cur, h.Path);
            if ((flags & HsSrcInDir) == 0 && empty >= 0) { MergeSlot(c, dest, empty, [h], 2); return; }
            MergeSlot(c, dest, 0, [h], 1);            // every slot is full, or it was put there before: keep it as alternates
        }
    }

    // Kai's saves without a game, and GENLIST.TXT's "I" line

    static uint RecId(byte[] nm12, uint date, uint size, uint dataCrc)
    {
        var b = new byte[24];
        nm12.AsSpan(0, 12).CopyTo(b);
        Be.Put32(b, 12, date);
        Be.Put32(b, 16, size);
        Be.Put32(b, 20, dataCrc);
        var hh = new System.IO.Hashing.Crc32();
        hh.Append(b);
        return hh.GetCurrentHashAsUInt32();
    }

    /// <summary>Notes a version copied into _GENERAL, so that the next save on the console keeps it when it differs.</summary>
    static void GimpNote(Ctx c, string path)
    {
        if (!c.GenImp || c.Gimp.Count >= GimpMax) return;
        byte[] rec;
        try { rec = c.Fs.ReadAll(path); }
        catch (IOException) { return; }
        if (rec.Length < BupFile.Hdr) return;
        var nm = new byte[12];
        rec.AsSpan(0x10, 11).CopyTo(nm);
        if (!BupFile.NameNorm(nm, nm)) return;
        uint date = Be.Get32(rec, 0x28), size = Be.Get32(rec, 0x2C);
        if (rec.Length < BupFile.Hdr + size) return;
        var hh = new System.IO.Hashing.Crc32();
        hh.Append(rec.AsSpan(BupFile.Hdr, (int)size));
        uint id = RecId(nm, date, size, hh.GetCurrentHashAsUInt32());
        if (!c.Gimp.Contains(id)) c.Gimp.Add(id);
    }

    /// <summary>Writes GENLIST.TXT with these versions added and its other lines kept. If this is cut off, the next import
    /// adds them again.</summary>
    static void GenlistAdd(Ctx c)
    {
        byte[] rec;
        try { rec = c.Fs.ReadAll(GenlistPath); }
        catch (FileNotFoundException) { rec = []; }
        catch (DirectoryNotFoundException) { rec = []; }
        var o = new List<byte> { (byte)'\n' };
        int i = 0;
        int cap = (int)(Rec / 2);
        while (i < rec.Length)
        {
            int a = i;
            while (i < rec.Length && rec[i] != (byte)'\n') i++;
            if (i > a && rec[a] != (byte)'I' && o.Count + (i - a) + 1 < cap)
            {
                for (int k = a; k < i; k++) o.Add(rec[k]);
                o.Add((byte)'\n');
            }
            if (i > a && rec[a] == (byte)'I')         // the ids already there stay
            {
                int k = a + 1;
                while (k + 9 <= i && rec[k] == (byte)' ' && c.Gimp.Count < GimpMax)
                {
                    uint v = 0;
                    for (int j = 0; j < 8; j++)
                    {
                        char ch = (char)rec[k + 1 + j];
                        v = v << 4 | (uint)(ch >= 'A' ? ch - 'A' + 10 : ch - '0');
                    }
                    if (!c.Gimp.Contains(v)) c.Gimp.Add(v);
                    k += 9;
                }
            }
            i++;
        }
        o.Add((byte)'I');
        foreach (var id in c.Gimp)
        {
            o.Add((byte)' ');
            foreach (var ch in id.ToString("X8", Inv)) o.Add((byte)ch);
        }
        o.Add((byte)'\n');
        c.Fs.MkDir(Saves);
        c.Fs.WriteReplace(GenlistPath, o.ToArray());
    }

    /// <summary>A record's header and data without anything after them, whatever its size; throws when the file is
    /// shorter.</summary>
    static byte[] ReadBig(Ctx c, string p, long len) => c.Fs.ReadAt(p, 0, BigLen(p, len));

    /// <summary>The length as an int. A file over 2 GB stops the import like a read error, never with an overflow.</summary>
    internal static int BigLen(string p, long len) =>
        len <= Array.MaxLength ? (int)len : throw new IOException($"{p}: {len} B is too large to copy");

    static bool Same11(Ent a, Ent b) => a.Hdr.AsSpan(0x10, 11).SequenceEqual(b.Hdr.AsSpan(0x10, 11));

    static byte[] PadName(byte[] name) { var b = new byte[12]; name.CopyTo(b, 0); return b; }

    /// <summary>The whole file, at most one internal record long.</summary>
    static byte[] ReadWhole(Ctx c, string p)
    {
        var b = c.Fs.ReadAll(p);
        if (b.Length + 4 > Rec) throw new IOException(global::VibeMenuCardManager.Core.About.AppLog.Say($"{p} is too large to import", $"{p}: {b.Length} B is over the {Rec - 4} B a record file can hold"));
        return b;
    }
}
