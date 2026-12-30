// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimp.c and pgsimpslot.c (BSD-3-Clause).
// The versions an import put into _GENERAL, for GENLIST.TXT's "I" line: the next save on the console keeps them when they differ.
using System.Globalization;
using System.IO.Hashing;
using System.Text;

namespace VibeMenuCardManager.Core.Saves;

sealed class GeneralList
{
    public const string ListPath = "/aether/SAVES/GENLIST.TXT";
    const int MaxIds = 128;
    const int MaxOtherLines = (SaveFiles.MaxRecordFile + 4) / 2;  // bytes, as the console's buffer has them

    readonly List<uint> ids = [];

    public void Note(CardFs card, string save)
    {
        if (ids.Count >= MaxIds) return;
        var file = card.ReadAll(save);
        if (file.Length < BupFile.Hdr) return;
        var name = SaveFiles.Name12(file.AsSpan(0x10, 11));
        if (!BupFile.NameNorm(name, name)) return;
        Add(IdOf(name, Be.Get32(file, 0x28), Be.Get32(file, 0x2C), Crc32.HashToUInt32(file.AsSpan(BupFile.Hdr))));   // with bytes after the data
    }

    bool Add(uint id)
    {
        if (ids.Contains(id)) return false;
        ids.Add(id);
        return true;
    }

    static uint IdOf(byte[] name12, uint date, uint size, uint dataCrc)
    {
        var b = new byte[24];
        name12.CopyTo(b, 0);
        Be.Put32(b, 12, date);
        Be.Put32(b, 16, size);
        Be.Put32(b, 20, dataCrc);
        return Crc32.HashToUInt32(b);
    }

    /// <summary>Writes GENLIST.TXT with these versions added and its other lines kept. If this is cut off, the next import
    /// adds them again.</summary>
    public void AddTo(CardFs card)
    {
        if (ids.Count == 0) return;
        byte[] list = TextWith(card);
        card.MkDir(SaveImporter.Saves);
        card.WriteReplace(ListPath, list);
    }

    byte[] TextWith(CardFs card)
    {
        var text = new StringBuilder("\n");
        foreach (var line in Lines(card))
            if (line[0] == 'I') AddIdsOf(line);
            else if (text.Length + line.Length + 1 < MaxOtherLines) text.Append(line).Append('\n');
        text.Append('I');
        foreach (var id in ids) text.Append(' ').Append(id.ToString("X8", CultureInfo.InvariantCulture));
        return Encoding.Latin1.GetBytes(text.Append('\n').ToString());
    }

    /// <summary>GENLIST.TXT with the console's id for each one an older Card Manager made without the bytes after a save's data; null
    /// when there is none. The console reads only the first ids: its own takes the old one's place, and that goes to the end.</summary>
    public static byte[]? WithMissingIds(CardFs card)
    {
        if (card.List(SaveImporter.Saves).All(e => "/aether/SAVES/" + e.Name != ListPath || e.Size > SaveFiles.MaxRecordFile)) return null;
        var list = new GeneralList();
        foreach (var line in Lines(card).Where(l => l[0] == 'I')) list.AddIdsOf(line);
        if (list.ids.Count == 0) return null;
        bool added = false;
        string set = SaveGen.Cur(card, "/aether/" + SaveImporter.General).Path;
        foreach (var e in card.List(set).Where(e => !e.IsDir && SaveFiles.IsSave(e.Name) && e.Size <= SaveFiles.MaxRecordFile))
        {
            if (list.ids.Count >= MaxIds || IdsOf(card.ReadAll(set + "/" + e.Name)) is not var (whole, dataOnly)) continue;
            int at = list.ids.IndexOf(dataOnly);
            if (at < 0 || !list.Add(whole)) continue;
            (list.ids[at], list.ids[^1]) = (whole, dataOnly);
            added = true;
        }
        return added ? list.TextWith(card) : null;
    }

    /// <summary>A save file's id as the console makes it, and as an older Card Manager did; null when they are the same.</summary>
    static (uint Whole, uint DataOnly)? IdsOf(byte[] file)
    {
        if (file.Length < BupFile.Hdr) return null;
        var name = SaveFiles.Name12(file.AsSpan(0x10, 11));
        uint date = Be.Get32(file, 0x28), size = Be.Get32(file, 0x2C);
        if (!BupFile.NameNorm(name, name) || size >= file.Length - BupFile.Hdr) return null;
        return (IdOf(name, date, size, Crc32.HashToUInt32(file.AsSpan(BupFile.Hdr))),
                IdOf(name, date, size, Crc32.HashToUInt32(file.AsSpan(BupFile.Hdr, (int)size))));
    }

    static string[] Lines(CardFs card)
    {
        try { return Encoding.Latin1.GetString(card.ReadAll(ListPath)).Split('\n', StringSplitOptions.RemoveEmptyEntries); }
        catch (Exception e) when (e is FileNotFoundException or DirectoryNotFoundException) { return []; }
    }

    void AddIdsOf(string line)
    {
        for (int at = 1; at + 9 <= line.Length && line[at] == ' ' && ids.Count < MaxIds; at += 9)
        {
            uint id = 0;
            foreach (char c in line.AsSpan(at + 1, 8)) id = id << 4 | (uint)(c >= 'A' ? c - 'A' + 10 : c - '0');
            Add(id);
        }
    }
}
