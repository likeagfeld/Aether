// Aether Card Manager, GPL-3.0-or-later.
// The command line (python -m omsat, tools/omsat) does what the Card Manager does on a card: the fixtures here are the
// ones tools/tests/test_cli.py holds the Python to, so a rebuild from either keeps the user's disc sets
// (USEREDIT.INI [DISCSETS]), the covers an earlier build baked in (ART.PAK merged forward), puts online discs in the
// same buckets (Gather) and writes a made Aether Online disc's cue the same way.
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

namespace VibeMenuCardManager.Tests.Card;

public class CliParityTests
{
    static JsonElement Fixture(string name) => JsonDocument.Parse(File.ReadAllText(Repo.P("contract/fixtures/" + name))).RootElement;

    [Fact]
    public void User_disc_sets_resolve_as_omsat_resolves_them()
    {
        foreach (var c in Fixture("discset_edits.json").GetProperty("cases").EnumerateArray())
        {
            string name = c.GetProperty("name").GetString()!;
            var items = c.GetProperty("items").EnumerateArray()
                         .Select(x => (x[0].GetString()!, x[1].GetString()!, x[2].GetInt32(), x[3].GetInt32())).ToList();
            var edits = DiscSetOverrides.Parse(c.GetProperty("useredit").GetString()!);
            Assert.True(c.GetProperty("expect_written").GetString() == DiscSetOverrides.Write(edits), name);
            var sets = DiscSets.Resolve(items, edits);
            var got = items.Select(it => (Set: 0, Alt: false, Disc: it.Item3, Total: it.Item4)).ToArray();
            for (int s = 0; s < sets.Count; s++)
                foreach (var (i, disc, alt) in sets[s].Members)
                    got[i] = (s + 1, alt, sets[s].User ? disc : items[i].Item3, sets[s].User ? sets[s].Total : items[i].Item4);
            var want = c.GetProperty("expect").EnumerateArray()
                        .Select(x => (x[0].GetInt32(), x[1].GetBoolean(), x[2].GetInt32(), x[3].GetInt32())).ToArray();
            Assert.True(want.SequenceEqual(got), $"{name}: want {string.Join(" ", want)}, got {string.Join(" ", got)}");
        }
    }

    [Fact]
    public void Art_merged_forward_is_byte_identical_to_omsat()
    {
        byte[] F(string n) => File.ReadAllBytes(Repo.P("contract/fixtures/" + n));
        Assert.Equal(F("merge.out.art.pak"), CardRebuilder.MergeArtForward(F("merge.old.art.pak"), F("merge.new.art.pak"), 20261119));
    }

    static SystemId? Sid(JsonElement product, JsonElement area) => product.ValueKind == JsonValueKind.Null ? null
        : new SystemId("", product.GetString()!, "", "", "", area.GetString() ?? "", "", "", new byte[256]);

    static readonly Dictionary<string, OnlineKind> Kinds = new() { ["none"] = OnlineKind.None, ["classic"] = OnlineKind.Classic, ["aether_online"] = OnlineKind.AetherOnline };
    static readonly Dictionary<BucketTarget, string> Targets = new()
    {
        [BucketTarget.Leave] = "leave", [BucketTarget.Japan] = "japan", [BucketTarget.Usa] = "usa", [BucketTarget.Homebrew] = "homebrew",
        [BucketTarget.AetherOnline] = "aether_online", [BucketTarget.Root] = "root",
    };

    [Fact]
    public void Online_buckets_and_the_gather_list_are_omsats()
    {
        var f = Fixture("buckets.json");
        foreach (var c in f.GetProperty("retail").EnumerateArray()) Assert.True(OnlineBuckets.IsRetailCode(c.GetString()), c.GetString());
        foreach (var c in f.GetProperty("not_retail").EnumerateArray()) Assert.False(OnlineBuckets.IsRetailCode(c.GetString()), c.GetString());
        foreach (var c in f.GetProperty("region").EnumerateArray())
            Assert.Equal(c[2].GetString(), Targets[OnlineBuckets.Region(Sid(c[0], c[1]))]);
        foreach (var c in f.GetProperty("clean_name").EnumerateArray()) Assert.Equal(c[1].GetString(), OnlineBuckets.CleanName(c[0].GetString()!));
        foreach (var g in f.GetProperty("gather").EnumerateArray())
        {
            using var t = new TempCard();
            var discs = new List<OnlineBuckets.Disc>();
            foreach (var d in g.GetProperty("discs").EnumerateArray())
            {
                string p = Path.Combine(t.Dir, d[0].GetString()!.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(p)!);
                File.WriteAllBytes(p, []);
                discs.Add(new(d[0].GetString()!, Kinds[d[1].GetString()!], Sid(d[2], d[3])));
            }
            var got = OnlineBuckets.Gather(t.Dir, discs).Select(i => $"{i.From}|{i.Folder}|{i.Name}|{Targets[i.Target]}|{i.Discs}|{i.Why}").ToList();
            var want = g.GetProperty("expect").EnumerateArray()
                        .Select(e => $"{e[0].GetString()}|{e[1].GetBoolean()}|{e[2].GetString()}|{e[3].GetString()}|{e[4].GetInt32()}|{e[5].GetString()}").ToList();
            Assert.Equal(want, got);
        }
    }

    [Fact]
    public void Online_man_is_byte_identical_to_omsats()
    {
        var f = Fixture("online_man.json");
        var now = DateTime.ParseExact(f.GetProperty("written").GetString()!, "yyyy-MM-dd'T'HH:mm:ss'Z'", System.Globalization.CultureInfo.InvariantCulture,
                                      System.Globalization.DateTimeStyles.AdjustToUniversal | System.Globalization.DateTimeStyles.AssumeUniversal);
        string commit = f.GetProperty("commit").GetString()!;
        foreach (var c in f.GetProperty("cases").EnumerateArray())
        {
            string name = c.GetProperty("name").GetString()!;
            using var t = new TempCard();
            foreach (var file in c.GetProperty("files").EnumerateObject())
            {
                string p = Path.Combine(t.Dir, file.Name.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(p)!);
                if (file.Value.TryGetProperty("text", out var text)) File.WriteAllBytes(p, System.Text.Encoding.ASCII.GetBytes(text.GetString()!));
                else
                {
                    using var z = new System.IO.Compression.ZLibStream(new MemoryStream(Convert.FromBase64String(file.Value.GetProperty("zlib_b64").GetString()!)),
                                                                        System.IO.Compression.CompressionMode.Decompress);
                    using var o = File.Create(p);
                    z.CopyTo(o);
                }
            }
            Directory.CreateDirectory(Path.Combine(t.Dir, "aether"));
            var manifest = Core.Online.SwitchboardManifest.Parse(c.GetProperty("games_json").GetRawText())!;
            var want = c.GetProperty("expect");
            if (want.ValueKind == JsonValueKind.Null)
                Assert.Throws<OnlineManifestException>(() => OnlineManifest.Build(t.Dir, now, manifest, commit: commit));
            else
                Assert.True(want.GetString() == System.Text.Encoding.ASCII.GetString(OnlineManifest.Build(t.Dir, now, manifest, commit: commit)!), name);
        }
        // ONLINE.MD5: the same cache bytes, the same Track 01s read
        var mc = f.GetProperty("md5_cache");
        var card = f.GetProperty("cases")[mc.GetProperty("case").GetInt32()];
        var games = Core.Online.SwitchboardManifest.Parse(card.GetProperty("games_json").GetRawText())!;
        foreach (var c in mc.GetProperty("cases").EnumerateArray())
        {
            string name = c.GetProperty("name").GetString()!;
            using var t = new TempCard();
            foreach (var file in card.GetProperty("files").EnumerateObject())
            {
                string p = Path.Combine(t.Dir, file.Name.Replace('/', Path.DirectorySeparatorChar));
                Directory.CreateDirectory(Path.GetDirectoryName(p)!);
                if (file.Value.TryGetProperty("text", out var text)) File.WriteAllBytes(p, System.Text.Encoding.ASCII.GetBytes(text.GetString()!));
                else
                {
                    using var z = new System.IO.Compression.ZLibStream(new MemoryStream(Convert.FromBase64String(file.Value.GetProperty("zlib_b64").GetString()!)),
                                                                        System.IO.Compression.CompressionMode.Decompress);
                    using var o = File.Create(p);
                    z.CopyTo(o);
                }
            }
            Directory.CreateDirectory(Path.Combine(t.Dir, "aether"));
            foreach (var m in mc.GetProperty("mtime_ns").EnumerateObject())
                File.SetLastWriteTimeUtc(Path.Combine(t.Dir, m.Name.Replace('/', Path.DirectorySeparatorChar)),
                                         new DateTime(DateTime.UnixEpoch.Ticks + m.Value.GetInt64() / 100, DateTimeKind.Utc));
            var cin = c.GetProperty("cache_in");
            var cache = new OnlineManifest.Md5Cache(cin.ValueKind == JsonValueKind.Null ? null
                                                    : OnlineManifest.Md5Cache.Parse(System.Text.Encoding.ASCII.GetBytes(cin.GetString()!)));
            Assert.True(c.GetProperty("expect").GetString() ==
                        System.Text.Encoding.ASCII.GetString(OnlineManifest.Build(t.Dir, now, games, commit: commit, cache: cache)!), name);
            Assert.Equal(c.GetProperty("reads").EnumerateArray().Select(r => r.GetString()), cache.Reads.Order(StringComparer.Ordinal));
            Assert.True(c.GetProperty("cache_out").GetString() == System.Text.Encoding.ASCII.GetString(cache.Data()!), name);
        }
    }

    [Fact]
    public void A_disc_image_reads_as_the_same_tracks_and_the_made_cue_is_the_same()
    {
        foreach (var c in Fixture("source_images.json").GetProperty("cases").EnumerateArray())
        {
            string name = c.GetProperty("name").GetString()!;
            using var t = new TempCard();
            foreach (var f in c.GetProperty("files").EnumerateObject()) File.WriteAllBytes(Path.Combine(t.Dir, f.Name), new byte[f.Value.GetInt64()]);
            string open = Path.Combine(t.Dir, c.GetProperty("open").GetString()!);
            if (c.GetProperty("text").ValueKind == JsonValueKind.String)
                File.WriteAllBytes(open, System.Text.Encoding.Latin1.GetBytes(c.GetProperty("text").GetString()!));
            var img = Core.Online.SourceImage.Open(open);
            var e = c.GetProperty("expect");
            if (e.ValueKind == JsonValueKind.Null) { Assert.True(img == null, name); continue; }
            Assert.True(img != null, name);
            Assert.Equal(e.GetProperty("kind").GetString(), img!.Kind);
            var want = e.GetProperty("tracks").EnumerateArray().Select(x => JsonSerializer.Serialize(x)).ToList();
            var got = img.Tracks.Select(x => JsonSerializer.Serialize(new object[] { x.No, x.Mode, Path.GetFileName(x.File), x.FileType, x.Offset, x.Length, x.Iso,
                x.Indices.Select(i => new long[] { i.No, i.Frames }).ToArray(), x.Extra.ToArray(), x.WholeFile, x.RawLength })).ToList();
            Assert.Equal(want, got);
            var names = e.GetProperty("names").EnumerateObject().ToDictionary(p => int.Parse(p.Name, System.Globalization.CultureInfo.InvariantCulture), p => p.Value.GetString()!);
            Assert.Equal(e.GetProperty("cue").GetString(), img.MadeCue("Game (USA) (Track 01).bin", names));
        }
    }
}
