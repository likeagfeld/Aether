// Aether Card Manager, GPL-3.0-or-later. From menu/launcher/pgsimp.c and pgsimpslot.c (BSD-3-Clause).
// The versions an import put into _GENERAL, for GENLIST.TXT's "I" line: the next save on the console keeps them when they differ.
using System.Globalization;
using System.IO.Hashing;
using System.Text;

namespace VibeMenuCardManager.Core.Saves;

sealed class GeneralList
{
    const string ListPath = "/aether/SAVES/GENLIST.TXT";
    const int MaxIds = 128;
    const int MaxOtherLines = (SaveFiles.MaxRecordFile + 4) / 2;  // bytes, as the console's buffer has them

    readonly List<uint> ids = [];

    public void Note(CardFs card, string save)
    {
        if (ids.Count >= MaxIds) return;
        var file = card.ReadAll(save);
        if (file.Length < BupFile.Hdr) return;
        var name = SaveFiles.Name12(file.AsSpan(0x10, 11));
        uint size = Be.Get32(file, 0x2C);
        if (!BupFile.NameNorm(name, name) || file.Length < BupFile.Hdr + size) return;
        Add(IdOf(name, Be.Get32(file, 0x28), size, Crc32.HashToUInt32(file.AsSpan(BupFile.Hdr, (int)size))));
    }

    void Add(uint id) { if (!ids.Contains(id)) ids.Add(id); }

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
        var text = new StringBuilder("\n");
        foreach (var line in Lines(card))
            if (line[0] == 'I') AddIdsOf(line);
            else if (text.Length + line.Length + 1 < MaxOtherLines) text.Append(line).Append('\n');
        text.Append('I');
        foreach (var id in ids) text.Append(' ').Append(id.ToString("X8", CultureInfo.InvariantCulture));
        card.MkDir(SaveImporter.Saves);
        card.WriteReplace(ListPath, Encoding.Latin1.GetBytes(text.Append('\n').ToString()));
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
