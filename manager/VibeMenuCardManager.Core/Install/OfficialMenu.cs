// Aether Card Manager, GPL-3.0-or-later.
// The official Satiator menu (/menu.bin), offered only when a card has none: both Aether modes need it (it auto-boots
// /autoboot.iso). Never bundled: downloaded from info.satiator.net at a pinned version, the zip and the menu.bin inside
// it both checked against pinned SHA-256s. v71 is the one proven on hardware (firmware 163, 2026-12-17).
using System.IO.Compression;
using System.Security.Cryptography;

namespace VibeMenuCardManager.Core.Install;

public enum MenuBinKind { Missing, Official, Other }

public sealed class OfficialMenuException(string message, Exception? inner = null) : Exception(message, inner);

public sealed record OfficialMenu(string Url, string ZipSha256, string BinSha256, int Version)
{
    public static readonly OfficialMenu Pinned = new("https://info.satiator.net/menu/satiator_menu000071.zip",
        "2f94875f6dd87c6774fb83cbb80fb84d24a26839f28e2f21c5ad54c91bc3710b",
        "860053b144984a008aa272847c4c2dcb14d140a72b6cb5957689e164cd9607e9", 71);

    const int MaxBytes = 4 << 20;

    static string Sha(byte[] b) => Convert.ToHexStringLower(SHA256.HashData(b));

    /// <summary>The card's /menu.bin: none, the pinned official one (by hash), or anything else.</summary>
    public MenuBinKind Kind(string root)
    {
        string p = Path.Combine(root, "menu.bin");
        try { return !File.Exists(p) ? MenuBinKind.Missing : Sha(File.ReadAllBytes(p)) == BinSha256 ? MenuBinKind.Official : MenuBinKind.Other; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return MenuBinKind.Other; }
    }

    /// <summary>Downloads the zip and returns its menu.bin, both hashes checked; throws OfficialMenuException otherwise.</summary>
    public async Task<byte[]> FetchAsync(HttpClient http, CancellationToken token = default)
    {
        byte[] zip;
        try
        {
            using var resp = await http.GetAsync(Url, HttpCompletionOption.ResponseHeadersRead, token);
            if (!resp.IsSuccessStatusCode) throw new OfficialMenuException($"the download failed ({(int)resp.StatusCode})");
            zip = await resp.Content.ReadAsByteArrayAsync(token);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or IOException)
        {
            throw new OfficialMenuException($"the download failed ({e.Message})", e);
        }
        if (zip.Length > MaxBytes || Sha(zip) != ZipSha256) throw new OfficialMenuException("the downloaded zip is not the expected one");
        try
        {
            using var z = new ZipArchive(new MemoryStream(zip), ZipArchiveMode.Read);
            var hits = z.Entries.Where(e => string.Equals(e.Name, "menu.bin", StringComparison.OrdinalIgnoreCase)).ToList();
            if (hits.Count != 1) throw new OfficialMenuException("the zip does not hold exactly one menu.bin");
            if (hits[0].Length > MaxBytes) throw new OfficialMenuException("the zip's menu.bin is too big");
            using var s = hits[0].Open();
            using var ms = new MemoryStream();
            await s.CopyToAsync(ms, token);
            byte[] bin = ms.ToArray();
            if (Sha(bin) != BinSha256) throw new OfficialMenuException("the zip's menu.bin is not the expected one");
            return bin;
        }
        catch (InvalidDataException e) { throw new OfficialMenuException("the downloaded zip does not read", e); }
    }
}
