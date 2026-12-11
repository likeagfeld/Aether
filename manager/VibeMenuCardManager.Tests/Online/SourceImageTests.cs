// Aether Card Manager, GPL-3.0-or-later.
// Making an Aether Online disc from the images users actually have (Core/Online/SourceImage.cs, OnlinePatcher.Survey):
// a merged .bin (one FILE, every track), a CloneCD .ccd/.img and a TOSEC .iso (Track 01's user data, each sector rebuilt
// as raw Mode 1 exactly as tools/omsat/mkpatches.py mode1_sector does) match the patch made against Redump's split
// Track 01; the made disc is split as Redump's with a cue that stays right when the patch grows Track 01; the user's files
// are never written; a .chd and the other region's release get a note. Synthetic images, plus (when the user's backup
// card is attached) the user's own merged Saturn Bomberman (USA) (1S) .bin against the bundled games list, read only.
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Core.Saves;
using VibeMenuCardManager.Tests.Update;
using VibeMenuCardManager.UI;

namespace VibeMenuCardManager.Tests.Online;

public class SourceImageTests
{
    static readonly string PatchUrl = OnlineGames.Base + "patches/test.bps";

    [Theory]
    [InlineData(0, 0xFC2B9DF2u)]
    [InlineData(16, 0x5F0351B9u)]
    [InlineData(1234, 0x0C15FF2Au)]
    [InlineData(70000, 0x3983CC04u)]
    public void A_mode1_sector_is_mkpatches_own(int lba, uint crc)
    {
        // python: zlib.crc32(mode1_sector(lba, bytes((i*7+3)&255 for i in range(2048))))
        var user = Enumerable.Range(0, 2048).Select(i => (byte)((i * 7 + 3) & 255)).ToArray();
        Assert.Equal(crc, Bps.Crc(Mode1Sector.Build(lba, user)));
        Assert.Equal(0x9EBE8CA1u, Bps.Crc(Mode1Sector.Build(5, new byte[2048])));
    }

    /// <summary>A data track of n raw Mode 1 sectors (a System ID in sector 0) and its user data.</summary>
    static (byte[] Raw, byte[] User) Data(int n, string product = "MK-81070", string area = "U")
    {
        var user = new byte[n * 2048];
        SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = area, ["title"] = "SATURN BOMBERMAN" }).CopyTo(user, 0);
        for (int i = 256; i < user.Length; i++) user[i] = (byte)(i * 13 >> 3);
        var raw = new byte[n * 2352];
        for (int s = 0; s < n; s++) Mode1Sector.Build(s, user.AsSpan(s * 2048, 2048), raw.AsSpan(s * 2352, 2352));
        return (raw, user);
    }

    static readonly byte[] Audio2 = TempCard.DataBytes(7, 2352 * 300), Audio3 = TempCard.DataBytes(9, 2352 * 200);

    sealed record Game(OnlineGames List, byte[] Source, byte[] Target, byte[] Patch);

    /// <summary>The games list with one game whose patch turns `source` into `target` (target grows by `grow` sectors).</summary>
    static Game List(byte[] source, int grow = 0, string region = "U", string tosec = "Saturn Bomberman (1996)(Hudson Soft)(US)")
    {
        var target = new byte[source.Length + grow * 2352];
        source.CopyTo(target, 0);
        for (int i = 2352 * 3 + 16; i < 2352 * 3 + 400; i++) target[i] ^= 0x33;
        byte[] patch = BpsWriter.Simple(source, target);
        string json = $$$"""
            {"version":1,"games":[{"match_id":"E5C67C32","title":"SATURN BOMBERMAN","seats":10,"min_players":2,"per_saturn":2,"folder":"Saturn Bomberman (USA)",
             "base":[{"product":"MK-81070","region":"{{{region}}}","version":"V1.003","redump":"Saturn Bomberman (USA) (1S)","tosec":"{{{tosec}}}",
                      "track01":{"size":{{{source.Length}}},"crc32":"{{{Bps.Crc(source):X8}}}"}}],
             "patches":[{"url":"{{{PatchUrl}}}","patch_crc32":"{{{Bps.Crc(patch.AsSpan(0, patch.Length - 4)):X8}}}","source":{"crc32":"{{{Bps.Crc(source):X8}}}","size":{{{source.Length}}}},
                         "target":{"crc32":"{{{Bps.Crc(target):X8}}}","size":{{{target.Length}}}},"file":"Saturn Bomberman (USA) (Track 01).bin"}]}]}
            """;
        return new Game(OnlineGames.Parse(json, "test")!, source, target, patch);
    }

    static FakeHttp Serve(byte[] patch) =>
        new(r => r.RequestUri!.ToString() == PatchUrl ? new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(patch) }
                                                     : new HttpResponseMessage(HttpStatusCode.NotFound));

    static string Msf(int sectors) => $"{sectors / 4500:00}:{sectors / 75 % 60:00}:{sectors % 75:00}";

    static Dictionary<string, string> Hashes(string dir) =>
        Directory.EnumerateFiles(dir, "*", SearchOption.AllDirectories).ToDictionary(f => f, f => Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(f))));

    static async Task<string> Make(string images, Game g, string card)
    {
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        var before = Hashes(images);
        var found = Assert.Single(OnlinePatcher.Find(g.List, images));
        var made = await OnlinePatcher.MakeAsync(new HttpClient(Serve(g.Patch)), new CardFs(card), found);
        Assert.Equal(before, Hashes(images));                                       // the user's files: only read
        return Path.Combine(card, "AetherOnlineGames", "Saturn Bomberman (USA)");
    }

    /// <summary>The made disc: Track 01 the target, Tracks 02 and 03 the audio, a cue whose INDEXes are each file's own.</summary>
    static void AssertMade(string dir, Game g)
    {
        Assert.Equal(g.Target, File.ReadAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (Track 01).bin")));
        string cue = File.ReadAllText(Path.Combine(dir, "Saturn Bomberman (USA).cue"));
        var img = SourceImage.Open(Path.Combine(dir, "Saturn Bomberman (USA).cue"))!;
        Assert.Equal(3, img.Tracks.Count);
        Assert.Equal(g.Target.Length, img.Track1.Length);
        Assert.Equal(Audio2, File.ReadAllBytes(img.Tracks[1].File));
        Assert.Equal(Audio3, File.ReadAllBytes(img.Tracks[2].File));
        Assert.Contains("  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n", cue);
        Assert.Equal(["Saturn Bomberman (USA) (Track 01).bin", "Saturn Bomberman (USA) (Track 02).bin", "Saturn Bomberman (USA) (Track 03).bin", "Saturn Bomberman (USA).cue"],
                     Directory.GetFiles(dir).Select(Path.GetFileName).Order(StringComparer.Ordinal).ToList());
    }

    [Theory]
    [InlineData(0)]
    [InlineData(40)]          // the patch grows Track 01 (Die Hard, WarCraft II): the cue stays right
    public async Task A_merged_bin_is_cut_where_Redump_cuts(int grow)
    {
        using var t = new TempCard();
        var (raw, _) = Data(60);
        var g = List(raw, grow);
        string dir = Path.Combine(t.Dir, "images", "Saturn Bomberman (USA) (1S)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (USA) (1S).bin"), [.. raw, .. Audio2, .. Audio3]);
        File.WriteAllText(Path.Combine(dir, "Saturn Bomberman (USA) (1S).cue"),
            "FILE \"Saturn Bomberman (USA) (1S).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
            $"  TRACK 02 AUDIO\r\n    INDEX 00 {Msf(60)}\r\n    INDEX 01 {Msf(60 + 150)}\r\n" +
            $"  TRACK 03 AUDIO\r\n    INDEX 00 {Msf(360)}\r\n    INDEX 01 {Msf(360 + 150)}\r\n");
        var img = SourceImage.Open(Path.Combine(dir, "Saturn Bomberman (USA) (1S).cue"))!;
        Assert.Equal("merged .bin", img.Kind);
        Assert.Equal(raw.Length, img.Track1.RawLength);
        var found = Assert.Single(OnlinePatcher.Find(g.List, Path.Combine(t.Dir, "images")));
        Assert.Equal("Redump", MakeOnlineWindow.MatchLabel(found));
        AssertMade(await Make(Path.Combine(t.Dir, "images"), g, Path.Combine(t.Dir, "card")), g);
    }

    [Fact]
    public async Task A_CloneCD_image_matches()
    {
        using var t = new TempCard();
        var (raw, _) = Data(60);
        var g = List(raw);
        string dir = Path.Combine(t.Dir, "images");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "bomberman.img"), [.. raw, .. Audio2, .. Audio3]);
        File.WriteAllText(Path.Combine(dir, "bomberman.ccd"),
            "[CloneCD]\r\nVersion=3\r\n[Disc]\r\nTocEntries=6\r\n[TRACK 1]\r\nMODE=1\r\nINDEX 1=0\r\n" +
            "[TRACK 2]\r\nMODE=0\r\nINDEX 0=60\r\nINDEX 1=210\r\n[TRACK 3]\r\nMODE=0\r\nINDEX 0=360\r\nINDEX 1=510\r\n");
        File.WriteAllBytes(Path.Combine(dir, "bomberman.sub"), new byte[96]);
        AssertMade(await Make(dir, g, Path.Combine(t.Dir, "card")), g);
    }

    // 2026-12-10 (the user's criterion (c): a Redump dump OR a TOSEC dump of the same release): a TOSEC-ISO set as the
    // TOSEC DAT pack's own cue has it -- Track 01 an .iso (2,048-byte user data), every audio track a .wav, Track 02's gap a
    // PREGAP line and the others' an INDEX 00 (Die Hard Arcade v1.001 (1996)(Sega)(US)[!].cue, TOSEC pack 2025-03-13).
    // Track 01 is rebuilt bit-exact (the patch's target), the .wav tracks and their gap lines are kept (the Satiator's
    // cue2desc reads WAVE and PREGAP, menu/launcher/cue2desc.c)
    // R11's feed (AetherFeed): a game carries the patched Track 01's md5 and the retail Track 01's; both are checked
    // before anything is written (the agreed flow: source md5 -> BPS -> target md5 -> write)
    [Fact]
    public async Task A_feed_games_md5s_are_checked_before_the_disc_is_written()
    {
        using var t = new TempCard();
        var (raw, _) = Data(60);
        var g = List(raw);
        string images = Path.Combine(t.Dir, "images");
        Directory.CreateDirectory(images);
        File.WriteAllBytes(Path.Combine(images, "Saturn Bomberman (USA) (1S).bin"), raw);
        File.WriteAllText(Path.Combine(images, "Saturn Bomberman (USA) (1S).cue"), "FILE \"Saturn Bomberman (USA) (1S).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n");
        string Md5(byte[] b) => Convert.ToHexStringLower(MD5.HashData(b));
        var tracks = new List<AetherFeedTrack> { new(1, Md5(raw), raw.Length) };
        foreach (var (target, source, ok) in new[] { (Md5(g.Target), Md5(raw), true), (new string('0', 32), Md5(raw), false),
                                                     (Md5(g.Target), new string('1', 32), false) })
        {
            var game = g.List.Games[0] with { TargetMd5 = target, Tracks = [new(1, source, raw.Length)] };
            var list = new OnlineGames { Games = [game], Origin = "test" };
            var found = Assert.Single(OnlinePatcher.Find(list, images));
            string card = Path.Combine(t.Dir, "card" + (ok ? "ok" : target[0] + source[..1]));
            Directory.CreateDirectory(Path.Combine(card, "aether"));
            if (ok)
                await OnlinePatcher.MakeAsync(new HttpClient(Serve(g.Patch)), new CardFs(card), found);
            else
            {
                await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeAsync(new HttpClient(Serve(g.Patch)), new CardFs(card), found));
                Assert.False(Directory.Exists(Path.Combine(card, "AetherOnlineGames", "Saturn Bomberman (USA)")));
            }
        }
    }

    [Fact]
    public async Task A_TOSEC_ISO_set_with_wav_tracks_and_a_pregap_line_is_made()
    {
        using var t = new TempCard();
        var (raw, user) = Data(60);
        var g = List(raw);
        string n = "Saturn Bomberman (1996)(Hudson Soft)(US)";
        string dir = Path.Combine(t.Dir, "images", n);
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, n + "(Track 01 of 03)[!].iso"), user);
        byte[] Wav(byte[] pcm) => [.. "RIFF"u8, .. BitConverter.GetBytes(36 + pcm.Length), .. "WAVEfmt "u8,
            .. BitConverter.GetBytes(16), .. BitConverter.GetBytes((short)1), .. BitConverter.GetBytes((short)2),
            .. BitConverter.GetBytes(44100), .. BitConverter.GetBytes(176400), .. BitConverter.GetBytes((short)4),
            .. BitConverter.GetBytes((short)16), .. "data"u8, .. BitConverter.GetBytes(pcm.Length), .. pcm];
        File.WriteAllBytes(Path.Combine(dir, n + "(Track 02 of 03)[!].wav"), Wav(Audio2));
        File.WriteAllBytes(Path.Combine(dir, n + "(Track 03 of 03)[!].wav"), Wav(Audio3));
        File.WriteAllText(Path.Combine(dir, n + "[!].cue"),
            "CATALOG 0000000000000\r\n" +
            $"FILE \"{n}(Track 01 of 03)[!].iso\" BINARY\r\n  TRACK 01 MODE1/2048\r\n    INDEX 01 00:00:00\r\n" +
            $"FILE \"{n}(Track 02 of 03)[!].wav\" WAVE\r\n  TRACK 02 AUDIO\r\n    PREGAP 00:02:00\r\n    INDEX 01 00:00:00\r\n" +
            $"FILE \"{n}(Track 03 of 03)[!].wav\" WAVE\r\n  TRACK 03 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n");
        var found = Assert.Single(OnlinePatcher.Find(g.List, Path.Combine(t.Dir, "images")));
        Assert.Equal("TOSEC US", MakeOnlineWindow.MatchLabel(found));
        string made = await Make(Path.Combine(t.Dir, "images"), g, Path.Combine(t.Dir, "card"));
        Assert.Equal(g.Target, File.ReadAllBytes(Path.Combine(made, "Saturn Bomberman (USA) (Track 01).bin")));
        string cue = File.ReadAllText(Path.Combine(made, "Saturn Bomberman (USA).cue"));
        Assert.Contains("TRACK 01 MODE1/2352", cue);
        Assert.Contains("WAVE", cue);
        Assert.Contains("PREGAP 00:02:00", cue);
    }

    // The same rebuild over a real Redump Track 01, when one is named (no game data in the repo; skipped otherwise):
    // AETHER_REDUMP_TRACK01=<a Redump Track 01 .bin>. Its user data (a TOSEC .iso's content) rebuilt with Mode1Sector must
    // give the .bin back byte for byte (measured 2026-12-10 with Die Hard Arcade (USA): md5 cf92e7e4, 28,096 sectors).
    [Fact]
    public void A_real_Redump_track_01_comes_back_from_its_user_data()
    {
        string? p = Environment.GetEnvironmentVariable("AETHER_REDUMP_TRACK01");
        if (p == null || !File.Exists(p)) return;
        byte[] bin = File.ReadAllBytes(p);
        Assert.Equal(0, bin.Length % Mode1Sector.Size);
        var sec = new byte[Mode1Sector.Size];
        for (int i = 0; i < bin.Length / Mode1Sector.Size; i++)
        {
            var raw = bin.AsSpan(i * Mode1Sector.Size, Mode1Sector.Size);
            Mode1Sector.Build(i, raw.Slice(16, Mode1Sector.User), sec);
            Assert.True(raw.SequenceEqual(sec), $"sector {i}");
        }
    }

    [Fact]
    public async Task A_TOSEC_iso_is_rebuilt_as_Redumps_track_01()
    {
        using var t = new TempCard();
        var (raw, user) = Data(60);
        var g = List(raw);
        string dir = Path.Combine(t.Dir, "images", "Saturn Bomberman (1996)(Hudson Soft)(US)");
        Directory.CreateDirectory(dir);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (1996)(Hudson Soft)(US)(Track 01 of 03).iso"), user);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (1996)(Hudson Soft)(US)(Track 02 of 03).bin"), Audio2);
        File.WriteAllBytes(Path.Combine(dir, "Saturn Bomberman (1996)(Hudson Soft)(US)(Track 03 of 03).bin"), Audio3);
        File.WriteAllText(Path.Combine(dir, "Saturn Bomberman (1996)(Hudson Soft)(US).cue"),
            "FILE \"Saturn Bomberman (1996)(Hudson Soft)(US)(Track 01 of 03).iso\" BINARY\r\n  TRACK 01 MODE1/2048\r\n    INDEX 01 00:00:00\r\n" +
            "FILE \"Saturn Bomberman (1996)(Hudson Soft)(US)(Track 02 of 03).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n" +
            "FILE \"Saturn Bomberman (1996)(Hudson Soft)(US)(Track 03 of 03).bin\" BINARY\r\n  TRACK 03 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n");
        var found = Assert.Single(OnlinePatcher.Find(g.List, Path.Combine(t.Dir, "images")));
        Assert.Equal("TOSEC US", MakeOnlineWindow.MatchLabel(found));
        string made = await Make(Path.Combine(t.Dir, "images"), g, Path.Combine(t.Dir, "card"));
        Assert.Equal(g.Target, File.ReadAllBytes(Path.Combine(made, "Saturn Bomberman (USA) (Track 01).bin")));
        Assert.Contains("TRACK 01 MODE1/2352", File.ReadAllText(Path.Combine(made, "Saturn Bomberman (USA).cue")));

        // a bare .iso (no cue) matches too, and a JP TOSEC name reads as such
        using var t2 = new TempCard();
        File.WriteAllBytes(Path.Combine(t2.Dir, "x.iso"), user);
        var jp = List(raw, tosec: "Saturn Bomberman (1995)(Hudson Soft)(JP)");
        Assert.Equal("TOSEC JP", MakeOnlineWindow.MatchLabel(Assert.Single(OnlinePatcher.Find(jp.List, t2.Dir))));
    }

    [Fact]
    public void A_chd_and_the_other_regions_release_get_a_note()
    {
        using var t = new TempCard();
        var (raw, _) = Data(60);
        var g = List(raw);
        File.WriteAllBytes(Path.Combine(t.Dir, "Saturn Bomberman (USA) (1S).chd"), new byte[64]);
        var s = OnlinePatcher.Survey(g.List, t.Dir);
        Assert.Empty(s.Found);
        Assert.Contains("CHD", s.Notes.Values.Single());
        Assert.Contains("Saturn Bomberman (USA) (1S)", s.Notes.Values.Single());

        using var t2 = new TempCard();
        var (jpRaw, _) = Data(60, "T-14305G", "J");
        File.WriteAllBytes(Path.Combine(t2.Dir, "Saturn Bomberman (Japan) (Track 1).bin"), jpRaw);
        File.WriteAllText(Path.Combine(t2.Dir, "Saturn Bomberman (Japan).cue"),
            "FILE \"Saturn Bomberman (Japan) (Track 1).bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n");
        var s2 = OnlinePatcher.Survey(g.List, t2.Dir);
        Assert.Empty(s2.Found);
        string note = s2.Notes.Values.Single();
        Assert.Contains("another region's release", note);
        Assert.Contains("US one only", note);

        // the same product code but another dump: says so
        using var t3 = new TempCard();
        var (other, _) = Data(61);
        File.WriteAllBytes(Path.Combine(t3.Dir, "SB.bin"), other);
        File.WriteAllText(Path.Combine(t3.Dir, "SB.cue"), "FILE \"SB.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n");
        Assert.Contains("another dump or revision", OnlinePatcher.Survey(g.List, t3.Dir).Notes.Values.Single());
    }

    const string Backup = @"G:\SATIATOR BACKUP\Saturn Bomberman (USA) (1S)";

    /// <summary>The user's own merged .bin (read only): its Track 01 is the bundled patch's source.</summary>
    [SkippableFact]
    public void The_users_merged_Saturn_Bomberman_matches_the_bundled_patch()
    {
        Skip.IfNot(Directory.Exists(Backup), "the user's backup card is not attached");
        var list = OnlineGames.Bundled;
        Skip.If(!list.Games.Any(g => g.Title == "SATURN BOMBERMAN" && g.Patches.Count > 0), "the bundled list has no Saturn Bomberman patch");
        var s = OnlinePatcher.Survey(list, Backup);
        var f = Assert.Single(s.Found, x => x.Game.Title == "SATURN BOMBERMAN");
        Assert.Equal("merged .bin", f.Image!.Kind);
        Assert.Equal(143_399_088, f.Image.Track1.RawLength);
        Assert.Equal("Redump", MakeOnlineWindow.MatchLabel(f));
    }
}

public class OnlineGameNamesTests
{
    [SkippableFact]
    public void Every_listed_game_has_its_GAMES_DB_name_and_one_entry_a_disc()
    {
        var db = VibeMenuCardManager.Core.Formats.BuiltInDb.Load();
        Skip.If(db == null, "no built-in GAMES.DB in this build");
        var list = OnlineGames.Bundled;
        var names = list.Games.ToDictionary(g => g.Title, g => OnlineGameNames.Resolve(g, db));
        Assert.All(names, kv => Assert.NotNull(kv.Value.Title));
        Assert.Equal("81070", names["SATURN BOMBERMAN"].Key);                     // Sega's MK-81070, as GAMES.DB keys it
        Assert.Equal("Saturn Bomberman", names["SATURN BOMBERMAN"].Title);
        Assert.Equal("Winter Heat", names["WINTER HEAT 4P"].Title);
        var shown = OnlineGameNames.OnePerDisc(list.Games);
        Assert.Contains(shown, g => g.Title == "WINTER HEAT 4P");
        Assert.Equal(shown.Count, shown.Select(g => g.Base[0].Product).Distinct().Count());
    }
}
