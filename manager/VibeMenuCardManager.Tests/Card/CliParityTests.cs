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

    /// <summary>The two modes: omsat.menuimage reads a card's mode as MenuImage does (both images, neither, another
    /// menu's /autoboot.iso, an unreadable alt image, the other menu's backup), and omsat.officialmenu pins the same
    /// official Satiator menu as OfficialMenu.Pinned. The installs in both modes are byte-compared by InstallerTests
    /// (manager/golden/expect/install_other_menu, keep_mode, to_other_menu, to_main, menu_bin).</summary>
    [SkippableFact]
    public void The_menu_image_rule_and_the_official_menu_pin_are_omsats()
    {
        string py = File.ReadAllText(Repo.P("tools/omsat/officialmenu.py"));
        string Const(string name) => System.Text.RegularExpressions.Regex.Match(py, $"^{name} = \"?([^\"\\n]*)\"?$", System.Text.RegularExpressions.RegexOptions.Multiline).Groups[1].Value;
        Assert.Equal(Core.Install.OfficialMenu.Pinned.Url, Const("URL"));
        Assert.Equal(Core.Install.OfficialMenu.Pinned.ZipSha256, Const("ZIP_SHA256"));
        Assert.Equal(Core.Install.OfficialMenu.Pinned.BinSha256, Const("BIN_SHA256"));
        Assert.Equal(Core.Install.OfficialMenu.Pinned.Version.ToString(System.Globalization.CultureInfo.InvariantCulture), Const("VERSION"));

        var cards = new (string Name, (string Rel, byte[] Data)[] Files)[]
        {
            ("none", []),
            ("another menu alone", [("autoboot.iso", MenuImages.Kai())]),
            ("main", [("autoboot.iso", MenuImages.Aether())]),
            ("other menu", [("autoboot.iso", MenuImages.Kai()), ("aether/Aether.iso", MenuImages.Aether())]),
            ("both", [("autoboot.iso", MenuImages.Aether()), ("aether/Aether.iso", MenuImages.Aether())]),
            ("an unreadable alt image", [("autoboot.iso", MenuImages.Aether()), ("aether/Aether.iso", "short"u8.ToArray())]),
            ("backups", [("autoboot.iso", MenuImages.Aether()), ("autoboot.iso.bak-20261101-100000", MenuImages.Kai()),
                         ("autoboot.iso.bak-20261201-100000", MenuImages.Aether())]),
            ("a backup behind another menu", [("autoboot.iso", MenuImages.Kai()), ("autoboot.iso.bak-20261101-100000", "Rings"u8.ToArray())]),
        };
        using var t = new TempCard();
        var want = new List<string>();
        foreach (var (name, files) in cards)
        {
            string root = Path.Combine(t.Dir, name.Replace(' ', '_'));
            Directory.CreateDirectory(root);
            foreach (var (rel, data) in files) MenuImages.Put(root, rel, data);
            want.Add($"{name}|{MenuImage.Active(root)}|{MenuImage.Mode(root) switch { MenuMode.Main => "main", MenuMode.OtherMenu => "other-menu", _ => "" }}|" +
                     $"{MenuImage.OtherMenuBackup(root)}|{MenuImage.RestorableBackup(root)}");
        }
        string script = "import sys\nfrom pathlib import Path\nfrom omsat import menuimage as m\n" +
                        "for a in sys.argv[1:]:\n    n, r = a.split('=', 1)\n" +
                        "    print('|'.join([n, m.active(r) or '', m.mode(r) or '', m.other_menu_backup(r) or '', m.restorable_backup(r) or '']))\n";
        var psi = new System.Diagnostics.ProcessStartInfo("python", ["-c", script, .. cards.Select(c => $"{c.Name}={Path.Combine(t.Dir, c.Name.Replace(' ', '_'))}")])
        {
            RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false, WorkingDirectory = Repo.P("tools"),
        };
        System.Diagnostics.Process? p;
        try { p = System.Diagnostics.Process.Start(psi); }
        catch (System.ComponentModel.Win32Exception) { p = null; }
        Skip.If(p == null, "no python on PATH");
        string got = p!.StandardOutput.ReadToEnd(), err = p.StandardError.ReadToEnd();
        p.WaitForExit();
        Assert.True(p.ExitCode == 0, err);
        Assert.Equal(want, got.Replace("\r", "").Split('\n', StringSplitOptions.RemoveEmptyEntries));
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
