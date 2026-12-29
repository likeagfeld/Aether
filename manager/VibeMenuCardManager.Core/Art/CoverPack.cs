// Aether Card Manager, GPL-3.0-or-later.
// Reads COVERS.PAK, the pack of covers next to the program, made by tools/omsat/coverpack.py. Pictures are read one at a time.
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Art;

/// <param name="FallbackRegion">The region (U, J or E) when this is another region's cover, else "".</param>
/// <param name="FallbackFrom">The database key of the game that cover belongs to.</param>
public sealed record CoverPackEntry(string Source, string Format, int Offset, int Size, int Width, int Height, uint Crc32,
                                    string FallbackRegion = "", string FallbackFrom = "")
{
    /// <summary>"US", "JP" or "EU" for another region's cover, else null.</summary>
    public string? FallbackLabel => FallbackRegion switch { "U" => "US", "J" => "JP", "E" => "EU", "" => null, var x => x };
}

public sealed class CoverPackData : IDisposable
{
    readonly Stream _stream;
    readonly long _dataOff;
    readonly Dictionary<string, List<CoverPackEntry>> _codes;
    public uint BuildDate { get; }
    public IReadOnlyDictionary<string, List<CoverPackEntry>> Codes => _codes;

    internal CoverPackData(Stream stream, long dataOff, uint buildDate, Dictionary<string, List<CoverPackEntry>> codes)
    {
        _stream = stream; _dataOff = dataOff; BuildDate = buildDate; _codes = codes;
    }

    /// <summary>Every cover for a code; empty when there is none.</summary>
    public IReadOnlyList<CoverPackEntry> For(string code) => _codes.TryGetValue(code, out var l) ? l : [];

    /// <summary>Reads and checks one picture.</summary>
    public byte[] Blob(CoverPackEntry e)
    {
        var buf = new byte[e.Size];
        lock (_stream)
        {
            _stream.Seek(_dataOff + e.Offset, SeekOrigin.Begin);
            int got = 0;
            while (got < buf.Length)
            {
                int n = _stream.Read(buf, got, buf.Length - got);
                if (n == 0) throw new Formats.FormatException($"range: blob at offset {e.Offset} runs past the end of the pack");
                got += n;
            }
        }
        if (Formats.CommonHeader.Crc32(buf) != e.Crc32) throw new Formats.FormatException("CRC: cover blob CRC mismatch");
        return buf;
    }

    public void Dispose() => _stream.Dispose();
}

public static class CoverPack
{
    static readonly byte[] Magic = "OMSATCVR"u8.ToArray();
    const int HeaderSize = 32;
    const ushort Version = 1;

    /// <summary>Where a package keeps the pack.</summary>
    public static string DefaultPath() => Path.Combine(AppContext.BaseDirectory, "covers", "COVERS.PAK");

    /// <summary>Opens that file; null when it is missing. Throws FormatException when it is damaged.</summary>
    public static CoverPackData? OpenDefault()
    {
        string p = DefaultPath();
        return File.Exists(p) ? Open(p) : null;
    }

    public static CoverPackData Open(string path) => ReadHeaderAndIndex(File.OpenRead(path));

    /// <summary>Tests: a small pack in memory. Never use this for the real one of about 90 MB.</summary>
    public static CoverPackData Read(byte[] data) => ReadHeaderAndIndex(new MemoryStream(data, writable: false));

    static CoverPackData ReadHeaderAndIndex(Stream s)
    {
        try
        {
            var header = new byte[HeaderSize];
            if (s.ReadAtLeast(header, HeaderSize, throwOnEndOfStream: false) < HeaderSize)
                throw new Formats.FormatException("range: file shorter than the 32 B header");
            if (!header.AsSpan(0, 8).SequenceEqual(Magic))
                throw new Formats.FormatException("magic: not an OMSATCVR cover pack");
            ushort version = Be.Get16(header, 8);
            if (version != Version) throw new Formats.FormatException($"version: unsupported {version}");
            uint indexLen = Be.Get32(header, 12), indexCrc = Be.Get32(header, 16), dataOff = Be.Get32(header, 20), buildDate = Be.Get32(header, 24);

            var indexBytes = new byte[indexLen];
            if (indexLen > 0 && s.ReadAtLeast(indexBytes, (int)indexLen, throwOnEndOfStream: false) < indexLen)
                throw new Formats.FormatException("range: index runs past the end of the file");
            if (Formats.CommonHeader.Crc32(indexBytes) != indexCrc) throw new Formats.FormatException("CRC: index CRC mismatch");
            if (dataOff != HeaderSize + indexLen) throw new Formats.FormatException("range: data_off does not follow the index");

            var codes = ParseIndex(indexBytes);
            return new CoverPackData(s, dataOff, buildDate, codes);
        }
        catch
        {
            s.Dispose();
            throw;
        }
    }

    static Dictionary<string, List<CoverPackEntry>> ParseIndex(byte[] indexBytes)
    {
        using var doc = JsonDocument.Parse(indexBytes);
        var root = doc.RootElement;
        if (!root.TryGetProperty("version", out var v) || v.GetInt32() != 1)
            throw new Formats.FormatException("index: unsupported version");
        var codes = new Dictionary<string, List<CoverPackEntry>>();
        if (!root.TryGetProperty("codes", out var codesEl)) return codes;
        foreach (var kv in codesEl.EnumerateObject())
        {
            var list = new List<CoverPackEntry>();
            foreach (var e in kv.Value.EnumerateArray())
                list.Add(new CoverPackEntry(
                    e.GetProperty("source").GetString() ?? "", e.GetProperty("format").GetString() ?? "",
                    e.GetProperty("offset").GetInt32(), e.GetProperty("size").GetInt32(),
                    e.GetProperty("width").GetInt32(), e.GetProperty("height").GetInt32(),
                    e.GetProperty("crc32").GetUInt32(),
                    e.TryGetProperty("fallback_region", out var fr) ? fr.GetString() ?? "" : "",
                    e.TryGetProperty("fallback_from", out var ff) ? ff.GetString() ?? "" : ""));
            codes[kv.Name] = list;
        }
        return codes;
    }
}
