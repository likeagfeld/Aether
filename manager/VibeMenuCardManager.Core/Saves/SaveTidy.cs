// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/tidy.c and r1.c (BSD-3-Clause); their functions keep their names here.
// Removes duplicate saves, each only after an identical copy was read. Must do exactly what the console does (manager/golden).
namespace VibeMenuCardManager.Core.Saves;

/// <summary>What Tidy found or removed.</summary>
public sealed class TidyResult
{
    public long Files;          // duplicates found, or removed when it runs for real
    public long Bytes;          // their size
    public int Bups, Bkps;      // of these, saves and copies of the console's memory
    public int Folders;         // empty folders removed
    public int Slots;           // save folders examined
    public int Skipped;         // folders or files left alone, with too many entries or too long a name
}

/// <summary>The console did not finish changing saves (JOURNAL.TXT): nothing was read or removed.</summary>
public sealed class TidyBusyException()
    : IOException("A save swap is unfinished -- launch a game first (the swap finishes), then tidy.");

public sealed class TidyCancelledException(TidyResult soFar) : OperationCanceledException("tidy cancelled")
{
    public TidyResult SoFar { get; } = soFar;
}

public sealed class TidyStoppedException(string message, TidyResult soFar, Exception inner) : Exception(message, inner)
{
    public TidyResult SoFar { get; } = soFar;
}

/// <summary>Tests only: each value breaks one rule.</summary>
[Flags]
internal enum TidyMutation { None = 0, CurrentNotKept = 1, NewestBackupNotKept = 2, NoRecheck = 4 }

public static class SaveTidy
{
    const string SavesDir = "/aether/SAVES";
    const string Journal = "/aether/SAVES/JOURNAL.TXT";
    const string BakDir = "/aether/SAVES/_BACKUP";
    const int Hdr = BupFile.Hdr;
    const long Rec = Hdr + 32768 + 4;                 // OM_PGS_REC
    const int FName = 20;                             // OM_PGS_FNAME
    const int SDir = 32, NSDir = 512, NFp = 16, Fpw = 80, Bkw = 32;
    /// <summary>The console's table sizes, which decide what it skips; the golden test compares them.</summary>
    public const int TCap = 912;
    public const int KCap = 2448;
    const int NamesCap = (int)(Rec / Bkw);            // names in the list of memory copies

    sealed record TEnt(uint Gen, long Size, string Fn, bool Alt = false) { public uint Crc; public bool Skip, Keep; }
    sealed record KEnt(uint Crc, uint Gen, int Dir, string Fn, bool Alt = false);

    sealed class Ctx
    {
        public required CardFs Fs;
        public required TidyResult R;
        public bool Run;
        public Action<string>? Say;
        public CancellationToken Cancel;
        public TidyMutation M;
        public readonly List<string> Dirs = [];
        public readonly List<KEnt> Kept = [];
    }

    /// <summary>Without `run` nothing is removed, and the counts say what would be. After TidyStoppedException it can be
    /// run again.</summary>
    public static TidyResult Run(CardFs fs, bool run, Action<string>? progress = null, CancellationToken cancel = default) =>
        Run(fs, run, progress, cancel, TidyMutation.None);

    internal static TidyResult Run(CardFs fs, bool run, Action<string>? progress, CancellationToken cancel, TidyMutation m)
    {
        var r = new TidyResult();
        var c = new Ctx { Fs = fs, R = r, Run = run, Say = progress, Cancel = cancel, M = m };
        try
        {
            fs.Verify();
            if (JournalPending(fs)) throw new TidyBusyException();
            foreach (var e in fs.List(SavesDir)) OnSaves(c, e);
            for (int i = 0; i < c.Dirs.Count; i++) TidyDir(c, i);    // slots are added to the list as their game is read
            TidyBackups(c);
        }
        catch (Exception e) when (e is (IOException or UnauthorizedAccessException) and not TidyBusyException)
        {
            throw new TidyStoppedException("TIDY STOPPED: " + e.Message, r, e);
        }
        return r;
    }

    /// <summary>True when a change of saves on the console is not finished. A journal that is too large to read is an
    /// error.</summary>
    static bool JournalPending(CardFs fs)
    {
        foreach (var p in new[] { Journal, Journal + ".NEW" })
        {
            if (fs.Absent(p)) continue;
            long n = new FileInfo(fs.Host(p)).Length;
            if (n + 4 > Rec) throw new IOException($"{p}: {n} B is over the {Rec - 4} B the journal check reads");
            return n > 0;
        }
        return false;
    }

    static void Check(Ctx c)
    {
        if (c.Cancel.IsCancellationRequested) throw new TidyCancelledException(c.R);
    }

    static bool Ext(string n, char a, char b, char x) =>
        n.Length > 4 && n[^4] == '.' && (n[^3] | 32) == a && (n[^2] | 32) == b && (n[^1] | 32) == x;

    static int Bytes(string s) => System.Text.Encoding.UTF8.GetByteCount(s);

    /// <summary>A path in a save folder, with its set and, with `alt`, that set's ALT folder.</summary>
    static string FPath2(string dir, uint gen, bool alt, string? fn)
    {
        string o = "/aether/" + dir;
        if (gen != 0) o = SaveGen.Dir(o, gen);
        if (alt) o += "/ALT";
        return fn != null ? o + "/" + fn : o;
    }

    /// <summary>The same without ALT.</summary>
    static string FPath(string dir, uint gen, string? fn) => FPath2(dir, gen, false, fn);

    static void OnSaves(Ctx c, CardFs.Entry e)
    {
        if (!e.IsDir || (e.Name[0] == '_' && e.Name != "_GENERAL")) return;   // other folders with '_' hold no games' saves
        if (e.NameBytes + 7 > SDir - 3 || c.Dirs.Count == NSDir) { c.R.Skipped++; return; }
        c.Dirs.Add("SAVES/" + e.Name);
    }

    static uint Crc(byte[] rec, uint ds)
    {
        var h = new System.IO.Hashing.Crc32();
        h.Append(rec.AsSpan(0x10, 0x20));
        h.Append(rec.AsSpan(Hdr, (int)ds));
        return h.GetCurrentHashAsUInt32();
    }

    static void TidyDir(Ctx c, int di)
    {
        Check(c);
        string dir = c.Dirs[di];
        c.R.Slots++;
        c.Say?.Invoke("TIDY: " + dir[6..]);
        string p = FPath(dir, 0, null);
        uint curg = SaveGen.Cur(c.Fs, p).Gen;
        var t = new List<TEnt>();
        bool over = false;
        var sh = new bool[1000];
        int subs = 0;
        void OnFile(CardFs.Entry e, uint gen, bool alt = false)
        {
            if (!Ext(e.Name, 'b', 'u', 'p')) return;
            if (e.NameBytes >= FName) { c.R.Skipped++; return; }      // too long for one of ours: left alone
            if (t.Count == TCap) { over = true; return; }
            t.Add(new TEnt(gen, e.Size, e.Name, alt));
        }
        foreach (var e in c.Fs.List(p))                               // its own files, sets and slots
        {
            int v;
            if (!e.IsDir) { OnFile(e, 0); continue; }
            if ((v = SaveGen.Num(e.Name, 3)) >= 0) sh[v] = true;
            else if (e.Name.Length == 2 && e.Name[0] == '0' && e.Name[1] is >= '1' and <= '9') subs |= 1 << (e.Name[1] - '0');
        }
        if (!dir[6..].Contains('/'))                                  // a game's folder: its slots come later
            for (int k = 1; k <= 9; k++)
                if ((subs & (1 << k)) != 0)
                {
                    if (c.Dirs.Count == NSDir) { c.R.Skipped++; continue; }
                    c.Dirs.Add(dir + "/0" + (char)('0' + k));
                }
        for (int s = 0; s < 1000; s++)
        {
            if (!sh[s]) continue;
            var g = GenBits(c, SaveGen.Shard(p, (uint)s * 100), (uint)s);
            for (int k = 0; k < 100; k++)
            {
                if (!g[k]) continue;
                uint gen = (uint)(s * 100 + k);
                foreach (var e in c.Fs.List(FPath(dir, gen, null))) if (!e.IsDir) OnFile(e, gen);
                foreach (var e in c.Fs.List(FPath2(dir, gen, true, null))) if (!e.IsDir) OnFile(e, gen, alt: true);
            }
        }
        if (over) { c.R.Skipped++; return; }                          // it cannot see everything, so it touches nothing
        foreach (var x in t)                                          // a checksum of each record's fields and data
        {
            string fp = FPath2(dir, x.Gen, x.Alt, x.Fn);
            byte[]? rec = ReadFile(c.Fs, fp);
            if (rec == null || BupFile.TryDecode(rec, (uint)rec.Length, out var d) != BupError.None) { x.Skip = true; continue; }
            x.Crc = Crc(rec, d!.DataSize);
            x.Keep = x.Gen == curg && (c.M & TidyMutation.CurrentNotKept) == 0;   // the current set stays, with its alternates
        }
        for (int i = 0; i < t.Count; i++)                             // without a copy in the current set, the newest one stays
        {                                                              // alternates are only compared with alternates
            if (t[i].Skip || t[i].Keep) continue;
            int best = i;
            for (int j = 0; j < t.Count; j++)
            {
                if (t[j].Skip || t[j].Crc != t[i].Crc || t[j].Alt != t[i].Alt) continue;
                if (t[j].Gen == curg && (c.M & TidyMutation.CurrentNotKept) == 0) { best = j; break; }
                if (t[j].Gen > t[best].Gen || (t[j].Gen == t[best].Gen && j < best)) best = j;
            }
            t[best].Keep = true;
        }
        for (int i = 0; i < t.Count; i++)                             // every other copy goes, but only through Drop's check
        {
            if (t[i].Skip || t[i].Keep) continue;
            int j = t.FindIndex(y => y.Keep && !y.Skip && y.Crc == t[i].Crc && y.Alt == t[i].Alt);
            if (j < 0) continue;
            string kp = FPath2(dir, t[j].Gen, t[j].Alt, t[j].Fn), fp = FPath2(dir, t[i].Gen, t[i].Alt, t[i].Fn);
            if (Drop(c, fp, [kp], out long size)) { c.R.Files++; c.R.Bups++; c.R.Bytes += size; }
        }
        if (c.Run)                                                    // empty sets, then empty folders of a hundred
            for (int s = 0; s < 1000; s++)
            {
                if (!sh[s]) continue;
                string shp = SaveGen.Shard(p, (uint)s * 100);
                var g = GenBits(c, shp, (uint)s);
                for (int k = 0; k < 100; k++)
                {
                    if (!g[k] || s * 100 + k == curg) continue;
                    RmIfEmpty(c, FPath2(dir, (uint)(s * 100 + k), true, null));   // the set's ALT first, then the set
                    RmEmptyGen(c, FPath(dir, (uint)(s * 100 + k), null));
                }
                RmIfEmpty(c, shp);
            }
        foreach (var x in t)                                          // remember the copies that stay, for the check of the memory copies
        {
            if (x.Skip || !x.Keep) continue;
            if (c.Kept.Count == KCap) { c.R.Skipped++; break; }
            c.Kept.Add(new KEnt(x.Crc, x.Gen, di, x.Fn, x.Alt));
        }
    }

    /// <summary>Marks the sets in one folder of a hundred.</summary>
    static bool[] GenBits(Ctx c, string shard, uint s)
    {
        var g = new bool[100];
        foreach (var e in c.Fs.List(shard))
        {
            int v;
            if (e.IsDir && (v = SaveGen.Num(e.Name, 5)) > 0 && (uint)v / 100 == s) g[v % 100] = true;
        }
        return g;
    }

    /// <summary>A file no larger than one record; null when it is larger.</summary>
    static byte[]? ReadFile(CardFs fs, string p)
    {
        long n = new FileInfo(fs.Host(p)).Length;
        if (n + 4 > Rec) return null;
        var b = fs.ReadAll(p);
        return b.Length + 4 > Rec ? null : b;
    }

    /// <summary>What is in a folder: its saves, and up to 8 other names; 9 means too much to be sure.</summary>
    static (int Bups, int Other, List<string> Names) Left(Ctx c, string p)
    {
        int bups = 0, other = 0;
        var names = new List<string>();
        foreach (var e in c.Fs.List(p))
        {
            if (e.IsDir) { other = 9; continue; }
            if (Ext(e.Name, 'b', 'u', 'p') || Ext(e.Name, 'b', 'k', 'p')) bups++;     // a save: the folder stays
            else if (other < 8 && e.NameBytes < FName) { names.Add(e.Name); other++; }
            else other = 9;
        }
        return (bups, other, names);
    }

    /// <summary>Removes a set's folder, never the current one's, when no save is left in it.</summary>
    static void RmEmptyGen(Ctx c, string gp)
    {
        var (bups, other, names) = Left(c, gp);
        if (bups > 0 || other > 8) return;
        foreach (var n in names) { Check(c); c.Fs.Delete(gp + "/" + n); }
        Check(c);
        c.Fs.RemoveDir(gp);
        c.R.Folders++;
    }

    static void RmIfEmpty(Ctx c, string p)
    {
        if (c.Fs.Absent(p)) return;                   // ALT may not exist
        var (bups, other, _) = Left(c, p);
        if (bups > 0 || other > 0) return;
        Check(c);
        c.Fs.RemoveDir(p);
        c.R.Folders++;
    }

    // copies of the console's memory
    /// <summary>The number at the start of a memory copy's name; `complete` is false for an unfinished one. 0 when it is
    /// none.</summary>
    public static uint BakSeq(string name, out bool complete)
    {
        var f = System.Text.Encoding.UTF8.GetBytes(name);
        uint v = 0;
        int k = 0, n = f.Length;
        complete = false;
        while (k < n && k < 5 && f[k] >= '0' && f[k] <= '9') v = v * 10 + (uint)(f[k++] - '0');
        if (k != 5 || v == 0 || n < 9) return 0;
        if (f[k] != '-' && f[k] != '.') return 0;
        int x = n - 4;
        if (f[x] != '.') return 0;
        if ((f[x + 1] | 32) == 'b' && (f[x + 2] | 32) == 'k' && (f[x + 3] | 32) == 'p') complete = true;
        else if (!((f[x + 1] | 32) == 't' && (f[x + 2] | 32) == 'm' && (f[x + 3] | 32) == 'p')) return 0;
        return v;
    }

    sealed class Bk
    {
        public readonly bool[] Sh = new bool[1000];
        public List<string>? Names;
        public uint Best;
        public string BestName = "";
        public int Ents;
    }

    static Bk ListBk(Ctx c, string p, bool names)
    {
        var b = new Bk { Names = names ? [] : null };
        foreach (var e in c.Fs.List(p))
        {
            b.Ents++;
            if (e.IsDir)
            {
                if (e.Name.Length == 3 && e.Name.All(ch => ch is >= '0' and <= '9')) b.Sh[int.Parse(e.Name, System.Globalization.CultureInfo.InvariantCulture)] = true;
                continue;
            }
            uint s;
            if (e.NameBytes >= Bkw || (s = BakSeq(e.Name, out bool complete)) == 0 || !complete) continue;
            if (s > b.Best) { b.Best = s; b.BestName = e.Name; }
            if (b.Names != null)
            {
                if (b.Names.Count == NamesCap) { c.R.Skipped++; continue; }
                b.Names.Add(e.Name);
            }
        }
        return b;
    }

    static string BkShard(int s) => BakDir + "/" + s.ToString("000", System.Globalization.CultureInfo.InvariantCulture);

    static void TidyBackups(Ctx c)
    {
        Check(c);
        c.Say?.Invoke("TIDY: BRAM BACKUPS");
        var root = ListBk(c, BakDir, names: true);
        string newest = "";
        for (int x = 999; x >= 0 && newest == ""; x--)               // the newest one is never removed
        {
            if (!root.Sh[x]) continue;
            var sh = ListBk(c, BkShard(x), names: false);
            if (sh.Best != 0) newest = BkShard(x) + "/" + sh.BestName;
        }
        if (newest == "" && root.Best != 0) newest = BakDir + "/" + root.BestName;
        if ((c.M & TidyMutation.NewestBackupNotKept) != 0) newest = "";
        foreach (var n in root.Names!)                                // older menus put them directly in the folder
        {
            string p = BakDir + "/" + n;
            if (p != newest) TidyBkp(c, p);
        }
        for (int s = 0; s < 1000; s++)
        {
            if (!root.Sh[s]) continue;
            string sp = BkShard(s);
            var sh = ListBk(c, sp, names: true);
            foreach (var n in sh.Names!)
            {
                string p = sp + "/" + n;
                if (p != newest) TidyBkp(c, p);
            }
            if (c.Run && ListBk(c, sp, names: false).Ents == 0)
            {
                Check(c);
                c.Fs.RemoveDir(sp);
                c.R.Folders++;
            }
        }
    }

    /// <summary>`n` bytes of a file; null when it is shorter.</summary>
    static byte[]? Span(CardFs fs, string p, long off, int n)
    {
        try { return fs.ReadAt(p, off, n); }
        catch (ShortReadException) { return null; }
    }

    /// <summary>Removes a memory copy when every save in it is also kept as a file.</summary>
    static void TidyBkp(Ctx c, string p)
    {
        if (c.Fs.Absent(p)) return;
        long fsz = new FileInfo(c.Fs.Host(p)).Length;
        var h = Span(c.Fs, p, 0, 64);
        if (h == null || !h.AsSpan(0, 8).SequenceEqual("OMSATBKP"u8)) return;
        int cnt = (h[10] << 8) | h[11];
        long off = 64 + cnt * 32L;
        var fp = new List<string>();
        for (int k = 0; k < cnt; k++)
        {
            if (off + Hdr > fsz) return;
            var rh = Span(c.Fs, p, off, Hdr);
            if (rh == null || BupFile.TryDecode(rh, (uint)Math.Min(uint.MaxValue, fsz - off), out var d) != BupError.None) return;
            uint ds = d!.DataSize;
            if (Hdr + ds > Rec) return;
            var rec = new byte[Hdr + ds];
            rh.CopyTo(rec, 0);
            if (ds > 0)
            {
                var data = Span(c.Fs, p, off + Hdr, (int)ds);
                if (data == null) return;
                data.CopyTo(rec, Hdr);
            }
            uint crc = Crc(rec, ds);
            var kept = c.Kept.Find(x => x.Crc == crc);
            if (kept == null) return;                                 // one save has no other copy: the memory copy stays
            string t = FPath2(c.Dirs[kept.Dir], kept.Gen, kept.Alt, kept.Fn);
            if (Bytes(t) >= Fpw) return;
            if (!fp.Contains(t))
            {
                if (fp.Count == NFp) return;
                fp.Add(t);
            }
            off += Hdr + ds + ((4 - (ds & 3)) & 3);
        }
        if (Drop(c, p, fp, out long size)) { c.R.Files++; c.R.Bkps++; c.R.Bytes += size; }
    }

    // the only place that removes a save
    /// <summary>Removes a save or a memory copy, or says that it would, only when each record in it is found byte for byte
    /// in one of `files`, read just now.</summary>
    static bool Drop(Ctx c, string path, IReadOnlyList<string> files, out long size)
    {
        Check(c);
        size = 0;
        if (c.Fs.Absent(path)) return false;                          // gone already
        size = new FileInfo(c.Fs.Host(path)).Length;
        if ((c.M & TidyMutation.NoRecheck) != 0) { if (c.Run) c.Fs.Delete(path); return true; }
        if (Ext(path, 'b', 'u', 'p'))
        {
            if (size < Hdr) return false;
            var r = c.Fs.ReadAt(path, 0, Hdr);
            if (BupFile.TryDecode(r, (uint)Math.Min(uint.MaxValue, size), out _) != BupError.None) return false;   // no record
            if (!Covered(c, r, path, Hdr, files)) return false;
        }
        else if (Ext(path, 'b', 'k', 'p'))                            // a memory copy: every record in it needs another copy
        {
            var h = Span(c.Fs, path, 0, 64);
            if (h == null || !h.AsSpan(0, 8).SequenceEqual("OMSATBKP"u8)) return false;
            int cnt = (h[10] << 8) | h[11];
            long off = 64 + cnt * 32L;
            for (int k = 0; k < cnt; k++)                             // each record's own header, then its data
            {
                if (off + Hdr > size) return false;
                var r = Span(c.Fs, path, off, Hdr);
                if (r == null || BupFile.TryDecode(r, (uint)Math.Min(uint.MaxValue, size - off), out var d) != BupError.None) return false;
                if (!Covered(c, r, path, off + Hdr, files)) return false;
                off += Hdr + d!.DataSize + ((4 - (d.DataSize & 3)) & 3);
            }
        }
        else return false;                                            // anything else is never removed here
        if (!c.Run) return true;
        c.Fs.Delete(path);
        return true;
    }

    /// <summary>True when one of `files` holds this record byte for byte.</summary>
    static bool Covered(Ctx c, byte[] r, string self, long doff, IReadOnlyList<string> files)
    {
        uint ds = Be.Get32(r, 0x2C);
        foreach (var p in files)
        {
            if (p == self || !Ext(p, 'b', 'u', 'p')) continue;
            if (c.Fs.Absent(p)) continue;
            long size = new FileInfo(c.Fs.Host(p)).Length;
            if (size < Hdr) continue;
            var h = Span(c.Fs, p, 0, Hdr);
            if (h == null) continue;
            if (BupFile.TryDecode(h, (uint)Math.Min(uint.MaxValue, size), out var d) != BupError.None) continue;   // damaged, so it does not count
            if (!h.AsSpan(0x10, 11).SequenceEqual(r.AsSpan(0x10, 11)) || !h.AsSpan(0x1C, 11).SequenceEqual(r.AsSpan(0x1C, 11)) ||
                h[0x27] != r[0x27] || d!.Date != Be.Get32(r, 0x28) || d.DataSize != ds)
                continue;
            if (SameBytes(c.Fs, self, doff, p, Hdr, ds)) return true;
        }
        return false;
    }

    static bool SameBytes(CardFs fs, string pa, long oa, string pb, long ob, uint len)
    {
        for (long x = 0; x < len; x += 2048)
        {
            int k = (int)Math.Min(2048, len - x);
            if (!fs.ReadAt(pa, oa + x, k).AsSpan().SequenceEqual(fs.ReadAt(pb, ob + x, k))) return false;
        }
        return true;
    }
}
