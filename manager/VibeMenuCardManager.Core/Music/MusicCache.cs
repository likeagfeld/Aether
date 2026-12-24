// Aether Card Manager, GPL-3.0-or-later.
// The menu music on this PC: <app-data>/music/<sha256>/BGM.MUS, fetched once and used for every card and by every
// later version (the app-data folder is the one the settings and the PC backups are in, never under the program's own
// folder). BGM.MUS.part is a download on its way; a file gets its final name only after its SHA-256 matched the pin.
// state.json beside them: whether the player wants the music, and which card copies were already checked.
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VibeMenuCardManager.Core.Music;

public sealed class MusicCache(string root)
{
    public string Root { get; } = root;

    public static MusicCache Default => OverrideForTests ?? new(Path.Combine(Backup.AppDataDir.Get(), "music"));

    static readonly AsyncLocal<MusicCache?> Override = new();
    /// <summary>Tests: a cache of the test's own, for this flow only.</summary>
    public static MusicCache? OverrideForTests { get => Override.Value; set => Override.Value = value; }

    public string PathOf(MusicFile f) => Path.Combine(Root, f.Sha256, f.Name);
    public string PartOf(MusicFile f) => PathOf(f) + ".part";
    /// <summary>The piece a download is on: checked, joined to the part, then deleted.</summary>
    public string PieceOf(MusicFile f) => PathOf(f) + ".piece";
    /// <summary>Beside the part: how much of it is whole, checked pieces (its size and time then).</summary>
    public string JoinedOf(MusicFile f) => PartOf(f) + ".ok";
    string MarkOf(MusicFile f) => PathOf(f) + ".ok";

    /// <summary>How much of the file a download has brought so far (0: none).</summary>
    public long PartBytes(MusicFile f)
    {
        try { return (File.Exists(PartOf(f)) ? new FileInfo(PartOf(f)).Length : 0) + (File.Exists(PieceOf(f)) ? new FileInfo(PieceOf(f)).Length : 0); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return 0; }
    }

    internal static string Stamp(string path)
    {
        var i = new FileInfo(path);
        return FormattableString.Invariant($"{i.Length} {i.LastWriteTimeUtc.Ticks}");
    }

    /// <summary>The music on this PC, checked: its path, or null when it is not here. A file that changed since it was
    /// checked is checked again, and one that does not match the pin is deleted.</summary>
    public string? Find(MusicFile f)
    {
        string p = PathOf(f);
        try
        {
            if (!File.Exists(p)) return null;
            if (new FileInfo(p).Length == f.Size)
            {
                if (File.Exists(MarkOf(f)) && File.ReadAllText(MarkOf(f)) == Stamp(p)) return p;
                if (HashAsync(p, default).GetAwaiter().GetResult() == f.Sha256) { File.WriteAllText(MarkOf(f), Stamp(p)); return p; }
            }
            File.Delete(p);
            File.Delete(MarkOf(f));
            return null;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    /// <summary>A file's SHA-256 (lower-case hex), read in pieces so it can be stopped and can tell how far it is.</summary>
    public static async Task<string> HashAsync(string path, CancellationToken token, IProgress<long>? progress = null)
    {
        using var h = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        await using var s = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20, useAsync: true);
        var buf = new byte[1 << 20];
        long done = 0;
        for (int n; (n = await s.ReadAsync(buf, token).ConfigureAwait(false)) > 0;)
        {
            h.AppendData(buf, 0, n);
            progress?.Report(done += n);
        }
        return Convert.ToHexStringLower(h.GetHashAndReset());
    }

    /// <summary>The download's part becomes the cached file. Only called once its size and SHA-256 matched.</summary>
    internal string Accept(MusicFile f)
    {
        File.Move(PartOf(f), PathOf(f), overwrite: true);
        File.WriteAllText(MarkOf(f), Stamp(PathOf(f)));
        return PathOf(f);
    }

    /// <summary>Takes a copy of the music from somewhere else on this PC or from a card (an older version's release
    /// folder, a card prepared before), so it is not downloaded again: copied in while its SHA-256 is worked out, and
    /// kept only when it is the pinned file. False: not there, or not that file.</summary>
    public async Task<bool> AdoptAsync(MusicFile f, string candidate, IProgress<(long Done, long Total)>? progress = null, CancellationToken token = default)
    {
        string tmp = PathOf(f) + ".adopt";
        try
        {
            if (!File.Exists(candidate) || new FileInfo(candidate).Length != f.Size) return false;
            Directory.CreateDirectory(Path.GetDirectoryName(tmp)!);
            string got;
            using (var h = IncrementalHash.CreateHash(HashAlgorithmName.SHA256))
            await using (var i = new FileStream(candidate, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20, useAsync: true))
            await using (var o = new FileStream(tmp, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 20, useAsync: true))
            {
                var buf = new byte[1 << 20];
                long done = 0;
                for (int n; (n = await i.ReadAsync(buf, token).ConfigureAwait(false)) > 0;)
                {
                    h.AppendData(buf, 0, n);
                    await o.WriteAsync(buf.AsMemory(0, n), token).ConfigureAwait(false);
                    progress?.Report((done += n, f.Size));
                }
                got = Convert.ToHexStringLower(h.GetHashAndReset());
            }
            if (got != f.Sha256) { File.Delete(tmp); return false; }
            File.Move(tmp, PathOf(f), overwrite: true);
            File.WriteAllText(MarkOf(f), Stamp(PathOf(f)));
            return true;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException)
        {
            Install.Installer.TryDelete(tmp);
            return false;
        }
        catch (OperationCanceledException)
        {
            Install.Installer.TryDelete(tmp);
            throw;
        }
    }

    /// <summary>Removes what a download left (the player gave it up for good).</summary>
    public void DropPart(MusicFile f)
    {
        Install.Installer.TryDelete(PartOf(f));
        Install.Installer.TryDelete(PieceOf(f));
        Install.Installer.TryDelete(JoinedOf(f));
    }

    // ---- manifest.json: the manifest last read from main, when it named a newer music version than the build's ----

    string ManifestPath => Path.Combine(Root, "manifest.json");

    public MusicManifest? Manifest()
    {
        try { return File.Exists(ManifestPath) ? MusicManifest.Parse(File.ReadAllText(ManifestPath)) : null; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return null; }
    }

    public void StoreManifest(string json)
    {
        try
        {
            Directory.CreateDirectory(Root);
            File.WriteAllText(ManifestPath + ".new", json);
            File.Move(ManifestPath + ".new", ManifestPath, overwrite: true);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    // ---- state.json ----

    string StatePath => Path.Combine(Root, "state.json");

    JsonObject State()
    {
        try { return File.Exists(StatePath) && JsonNode.Parse(File.ReadAllText(StatePath)) is JsonObject o ? o : []; }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { return []; }
    }

    void Save(JsonObject o)
    {
        try
        {
            Directory.CreateDirectory(Root);
            File.WriteAllText(StatePath, o.ToJsonString());
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
    }

    /// <summary>The player's answer to "Add the menu music": null until asked; true, and every later card preparation
    /// goes on with the download by itself; false ("Not now"), and it is only offered in Menu settings.</summary>
    public bool? Wanted
    {
        get => State()["wanted"] is JsonValue v && v.TryGetValue(out bool b) ? b : null;
        set { var s = State(); s["wanted"] = value; Save(s); }
    }

    static string CardKey(string cardFile, MusicFile f) => f.Sha256[..16] + " " + Stamp(cardFile);

    /// <summary>A card's music file that was already checked against the pin (by its size and time: a card's 945 MB
    /// are read once, not at every update).</summary>
    public bool KnownOnCard(string cardFile, MusicFile f)
    {
        try { return State()["cards"] is JsonArray a && a.Any(x => x?.GetValue<string>() == CardKey(cardFile, f)); }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or FormatException) { return false; }
    }

    public void RememberCard(string cardFile, MusicFile f)
    {
        try
        {
            var s = State();
            if (s["cards"] is not JsonArray a) s["cards"] = a = [];
            string key = CardKey(cardFile, f);
            if (a.Any(x => x?.GetValue<string>() == key)) return;
            while (a.Count >= 64) a.RemoveAt(0);
            a.Add(key);
            Save(s);
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or FormatException) { }
    }
}
