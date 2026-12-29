// Aether Card Manager, GPL-3.0-or-later.
// OnlineBuckets: what a disc is, by the boot files on it.
using System.Buffers.Binary;
using System.Collections.Concurrent;
using System.Text;
using VibeMenuCardManager.Core.Disc;

namespace VibeMenuCardManager.Core.Card;

public static partial class OnlineBuckets
{
    const int SectorData = 2048;
    static readonly byte[] Sync = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00];
    static readonly ConcurrentDictionary<(string Path, long Size, DateTime Time), OnlineKind> Cache = new();

    /// <summary>The file an image's data is in: an .iso itself, or a .cue's first file; null when it is missing.</summary>
    static string? DataTrack(string image)
    {
        if (!image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase)) return File.Exists(image) ? image : null;
        string text;
        try
        {
            using var f = File.OpenRead(image);
            var start = new byte[Math.Min(4096, f.Length)];
            f.ReadExactly(start);
            text = Encoding.Latin1.GetString(start);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
        string? first = SystemIdReader.CueFiles(text).FirstOrDefault();
        if (first == null) return null;
        string track = Path.Combine(Path.GetDirectoryName(image)!, first);
        return File.Exists(track) ? track : null;
    }

    /// <summary>What an image is, on the card or this PC. Kept by path, size and time. Never throws: an unreadable disc is
    /// None.</summary>
    public static OnlineKind Detect(string image)
    {
        string? track = DataTrack(image);
        if (track == null) return OnlineKind.None;
        FileInfo info;
        try { info = new FileInfo(track); if (!info.Exists) return OnlineKind.None; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException) { return OnlineKind.None; }
        var key = (Path.GetFullPath(image), info.Length, info.LastWriteTimeUtc);
        if (Cache.TryGetValue(key, out var kind)) return kind;
        // our own boot files make it an Aether disc only with a payload; the older folder without one is a classic disc
        if (HasFrontEndBin(track)) kind = HasPayload(image) ? OnlineKind.AetherOnline : OnlineKind.Classic;
        else kind = HasOwnBoot(track) && HasPayload(image) ? OnlineKind.AetherOnline : OnlineKind.None;
        Cache[key] = kind;
        return kind;
    }

    static bool HasPayload(string image) => image.EndsWith(".cue", StringComparison.OrdinalIgnoreCase) && OnlineIndex.ReadDisc(image) != null;

    /// <summary>True when the disc has the folder and file of a classic online game.</summary>
    public static bool HasFrontEndBin(string track) => HasImage(track, own: false);

    /// <summary>Our own boot folder and file on an online disc (online/tools/mkdisc.py).</summary>
    internal const string OwnDir = "AETHER", OwnFile = "SB.BIN";

    /// <summary>True when the disc has our own boot file.</summary>
    static bool HasOwnBoot(string track) => HasImage(track, own: true);

    static bool HasImage(string track, bool own)
    {
        try
        {
            using var f = File.OpenRead(track);
            var head = new byte[16];
            int n = f.Read(head, 0, 16);
            int sectorSize = 2048, dataOffset = 0;
            if (n == 16 && head.AsSpan(0, 12).SequenceEqual(Sync)) { sectorSize = 2352; dataOffset = head[15] == 2 ? 24 : 16; }
            byte[] Sector(long lba)
            {
                long at = lba * sectorSize + dataOffset;
                if (at + SectorData > f.Length) return [];
                f.Position = at;
                var sector = new byte[SectorData];
                f.ReadExactly(sector);
                return sector;
            }
            var volume = Sector(16);
            if (volume.Length < 170 || !volume.AsSpan(1, 5).SequenceEqual("CD001"u8)) return false;
            uint rootLba = BinaryPrimitives.ReadUInt32LittleEndian(volume.AsSpan(158)), rootSize = BinaryPrimitives.ReadUInt32LittleEndian(volume.AsSpan(166));
            bool Has(string folder, string file) => Find(Sector, rootLba, rootSize, folder, dir: true) is { } found && Find(Sector, found.Lba, found.Size, file, dir: false) != null;
            return own ? Has(OwnDir, OwnFile) : Has("XBAND", "XBAND.BIN");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or ArgumentException or IndexOutOfRangeException) { return false; }
    }

    /// <summary>A file or folder by its name in an ISO 9660 directory.</summary>
    static (uint Lba, uint Size)? Find(Func<long, byte[]> sector, uint lba, uint size, string name, bool dir)
    {
        for (uint s = 0; s < Math.Min(64u, (size + SectorData - 1) / SectorData); s++)
        {
            var records = sector(lba + s);
            int i = 0;
            while (i + 34 <= records.Length)
            {
                int length = records[i];
                if (length == 0) break;
                if (length < 34 || i + length > records.Length) return null;
                int nameLength = records[i + 32];
                if (33 + nameLength > length) return null;
                string recordName = Encoding.ASCII.GetString(records, i + 33, nameLength).Split(';')[0];
                if (Same(recordName, name) && ((records[i + 25] & 2) != 0) == dir)
                    return (BinaryPrimitives.ReadUInt32LittleEndian(records.AsSpan(i + 2)), BinaryPrimitives.ReadUInt32LittleEndian(records.AsSpan(i + 10)));
                i += length;
            }
        }
        return null;
    }
}
