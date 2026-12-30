// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimpfile.c (BSD-3-Clause).
// A folder of save files on the card: which versions it has, and one more put into it under a new name.
namespace VibeMenuCardManager.Core.Saves;

sealed class SaveFiles(ImportRun run, string path)
{
    public const int MaxRecordFile = BupFile.Hdr + 32768;         // a file with a whole console memory's record
    public const int FileNameBytes = 20;                          // "<11>~9.BUP" with the console's NUL
    const int MaxSaves = 256;

    readonly List<string> files = [];                             // "" for a name that is too long, so never one of ours
    readonly List<byte[]?> records = [];                          // each file's record name; null: not readable
    bool read, full;

    /// <summary>It has more saves than the console looks at: left alone.</summary>
    public bool IsFull { get { Read(); return full; } }

    /// <summary>True when a file here has this version of the record; `another`: one has the record at all.</summary>
    public bool Has(byte[] name, string save, byte[] header, out bool another)
    {
        Read();
        another = false;
        for (int i = 0; i < files.Count; i++)
        {
            if (records[i] is not byte[] record || !record.AsSpan().SequenceEqual(name)) continue;
            another = true;
            string own = path + "/" + files[i];
            if (SameSave(run.Card, save, header, own, run.Card.ReadAt(own, 0, BupFile.Hdr))) return true;
        }
        return false;
    }

    /// <summary>Writes a new file, first as ".IMP"; makes the folder when needed.</summary>
    public void Add(byte[] name, byte[] data)
    {
        Read();
        run.StopIfCancelled();
        run.Card.Verify();                                        // before anything of this file reaches the card
        MakeFolder();
        string file = SaveNames.FileName(name, files) ?? throw new IOException($"no free file name in {path}");
        run.Card.WriteVerifyRename($"{path}/{file}.IMP", $"{path}/{file}", data);
        if (files.Count >= MaxSaves) return;
        files.Add(file);
        records.Add(name);
    }

    void Read()
    {
        if (read) return;
        read = true;
        foreach (var e in run.Card.List(path).Where(e => !e.IsDir && IsSave(e.Name)))
        {
            if (files.Count >= MaxSaves) { full = true; continue; }
            files.Add(e.NameBytes >= FileNameBytes ? "" : e.Name);
        }
        foreach (var file in files) records.Add(file == "" ? null : RecordOf(path + "/" + file));
    }

    byte[]? RecordOf(string file)
    {
        byte[] header;
        try { header = run.Card.ReadAt(file, 0, BupFile.Hdr); }
        catch (ShortReadException) { return null; }
        uint length = unchecked((uint)BupFile.Hdr + Be.Get32(header, 0x2C));
        return BupFile.TryDecode(header, length, out var d) == BupError.None ? Name12(d!.Name) : null;
    }

    void MakeFolder()
    {
        for (int i = Card.CardPaths.Root.Length + 1; i <= path.Length; i++)   // after "/aether/"
            if (i == path.Length || path[i] == '/') run.Card.MkDir(path[..i]);
    }

    public static bool IsSave(string file) => file.Length > 4 && file.EndsWith(".bup", StringComparison.OrdinalIgnoreCase);

    /// <summary>A record's name, padded with NULs.</summary>
    public static byte[] Name12(ReadOnlySpan<byte> name) { var b = new byte[12]; name.CopyTo(b); return b; }

    public static bool SameName(byte[] header, byte[] other) => header.AsSpan(0x10, 11).SequenceEqual(other.AsSpan(0x10, 11));

    /// <summary>True when two files' records have the same date, size and data.</summary>
    public static bool SameSave(CardFs card, string a, byte[] headerA, string b, byte[] headerB)
    {
        uint size = Be.Get32(headerA, 0x2C);
        if (Be.Get32(headerA, 0x28) != Be.Get32(headerB, 0x28) || size != Be.Get32(headerB, 0x2C)) return false;
        for (long at = 0; at < size; at += 2048)
        {
            int n = (int)Math.Min(2048, size - at);
            if (!card.ReadAt(a, BupFile.Hdr + at, n).AsSpan().SequenceEqual(card.ReadAt(b, BupFile.Hdr + at, n))) return false;
        }
        return true;
    }

    /// <summary>The whole file, at most one record of the console's memory long.</summary>
    public static byte[] ReadFile(CardFs card, string path)
    {
        var b = card.ReadAll(path);
        if (b.Length <= MaxRecordFile) return b;
        throw new IOException(About.AppLog.Say($"{path} is too large to import", $"{path}: {b.Length} B is over the {MaxRecordFile} B a record file can hold"));
    }

    /// <summary>A record's header and data without anything after them, whatever its size; throws when the file is
    /// shorter. One over 2 GB stops the import like a read error, never with an overflow.</summary>
    public static byte[] ReadRecord(CardFs card, string path, long length) => card.ReadAt(path, 0, ArrayLength(path, length));

    internal static int ArrayLength(string path, long length) =>
        length <= Array.MaxLength ? (int)length : throw new IOException($"{path}: {length} B is too large to copy");
}
