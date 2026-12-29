// Aether Card Manager, GPL-3.0-or-later.
// The menu music on this PC, in the app-data folder, so that it is downloaded only once for all cards and versions.
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace VibeMenuCardManager.Core.Music;

public sealed class MusicCache(string root)
{
    public string Root { get; } = root;

    public static MusicCache Default => OverrideForTests ?? new(Path.Combine(Backup.AppDataDir.Get(), "music"));

    static readonly AsyncLocal<MusicCache?> Override = new();
    /// <summary>Tests: a cache of their own, for this flow only.</summary>
    public static MusicCache? OverrideForTests { get => Override.Value; set => Override.Value = value; }

    public string PathOf(MusicFile f) => Path.Combine(Root, f.Sha256, f.Name);
    public string PartOf(MusicFile f) => PathOf(f) + ".part";
    /// <summary>The piece being downloaded.</summary>
    public string PieceOf(MusicFile f) => PathOf(f) + ".piece";
    /// <summary>A note of how much of the part is made of checked pieces.</summary>
    public string JoinedOf(MusicFile f) => PartOf(f) + ".ok";
    string MarkOf(MusicFile f) => PathOf(f) + ".ok";

    /// <summary>How much of the file is here so far.</summary>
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

    /// <summary>The path of the music when it is here and right, else null. A changed file is checked again and deleted
    /// when it is wrong.</summary>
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

    /// <summary>A file's SHA-256, with progress and a way to stop.</summary>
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

    /// <summary>Gives the finished download its final name. Only call this once size and SHA-256 were right.</summary>
    internal string Accept(MusicFile f)
    {
        File.Move(PartOf(f), PathOf(f), overwrite: true);
        File.WriteAllText(MarkOf(f), Stamp(PathOf(f)));
        return PathOf(f);
    }

    /// <summary>Takes a copy from elsewhere on this PC or from a card, but only when it is exactly the right file.</summary>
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

    /// <summary>Deletes what a download left.</summary>
    public void DropPart(MusicFile f)
    {
        Install.Installer.TryDelete(PartOf(f));
        Install.Installer.TryDelete(PieceOf(f));
        Install.Installer.TryDelete(JoinedOf(f));
    }

    // the newest manifest read from main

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

    // what the player answered, and which copies were checked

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

    /// <summary>The player's answer: null before the question; true downloads without asking again; false offers it only in
    /// Menu settings.</summary>
    public bool? Wanted
    {
        get => State()["wanted"] is JsonValue v && v.TryGetValue(out bool b) ? b : null;
        set { var s = State(); s["wanted"] = value; Save(s); }
    }

    static string CardKey(string cardFile, MusicFile f) => f.Sha256[..16] + " " + Stamp(cardFile);

    /// <summary>True when a card's copy was checked before and has not changed since; reading 945 MB each time would take
    /// too long.</summary>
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
