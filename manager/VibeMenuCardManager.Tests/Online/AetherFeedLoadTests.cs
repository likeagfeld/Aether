// Aether Card Manager, GPL-3.0-or-later.
// AetherFeed.LoadAsync: the channel's feed (online/aether/games.json on its branch) and each offered game's patch, sha256-checked and kept in the app-data
// folder, as OnlineGames (the model the patcher and the window already use), with the hardware status.
using System.Net;
using System.Security.Cryptography;
using System.Text;
using VibeMenuCardManager.Core.Online;
using VibeMenuCardManager.Tests.Update;

namespace VibeMenuCardManager.Tests.Online;

public class AetherFeedLoadTests
{
    static byte[] Num(long x)
    {
        var o = new List<byte>();
        while (true)
        {
            byte b = (byte)(x & 0x7F);
            x >>= 7;
            if (x == 0) { o.Add((byte)(b | 0x80)); return [.. o]; }
            o.Add(b);
            x--;
        }
    }

    /// <summary>A BPS that writes the whole target with one TargetRead (enough for the loader, which reads the header).</summary>
    internal static byte[] Patch(byte[] source, byte[] target)
    {
        var o = new List<byte>();
        o.AddRange("BPS1"u8.ToArray());
        o.AddRange(Num(source.Length)); o.AddRange(Num(target.Length)); o.AddRange(Num(0));
        o.AddRange(Num(((long)(target.Length - 1) << 2) | 1)); o.AddRange(target);
        o.AddRange(BitConverter.GetBytes(Bps.Crc(source))); o.AddRange(BitConverter.GetBytes(Bps.Crc(target)));
        o.AddRange(BitConverter.GetBytes(Bps.Crc([.. o])));
        return [.. o];
    }

    static string Hex(byte[] b) => Convert.ToHexStringLower(b);

    static readonly byte[] Src = Encoding.ASCII.GetBytes(new string('s', 2352 * 3)), Tgt = Encoding.ASCII.GetBytes(new string('t', 2352 * 3));
    static readonly byte[] Bp = Patch(Src, Tgt);

    static string Feed(string sha) => $$"""
        {"format":1,"games":[{"disc":"SBWH4","title":"WINTER HEAT 4P","display_name":"Winter Heat (Aether)","match_id":"5AD43FB7","seats":4,"min_players":2,
          "players_per_saturn":1,"aether_ready":true,"aether_compat":1,
          "source":{"release":"Winter Heat (USA)","product":"MK-81129","region":"U","tracks":[{"track":1,"md5":"{{Hex(MD5.HashData(Src))}}","size":{{Src.Length}}},
                                                            {"track":2,"md5":"cccccccccccccccccccccccccccccccc","size":2352}]},
          "target":{"track01_md5":"{{Hex(MD5.HashData(Tgt))}}",
                    "bps":"patches/SBWH4.bps","bps_sha256":"{{sha}}"},"hardware":"untested","version":"v0.1","changes":"Initial Release","notes":"probe build"}]}
        """;

    static FakeHttp Web(string feed, byte[] bps) => new(r => r.RequestUri!.ToString() switch
    {
        AetherFeed.Url => new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(feed) },
        "https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/patches/SBWH4.bps" => new HttpResponseMessage(HttpStatusCode.OK) { Content = new ByteArrayContent(bps) },
        _ => new HttpResponseMessage(HttpStatusCode.NotFound),
    });

    [Fact]
    public async Task The_feed_and_its_patches_load_as_online_games_and_are_kept()
    {
        using var t = new TempCard();
        var web = Web(Feed(Hex(SHA256.HashData(Bp))), Bp);
        var got = await AetherFeed.LoadAsync(new HttpClient(web), t.Dir);
        var g = Assert.Single(got.Games);
        Assert.Equal("fetched", got.Origin);
        Assert.Equal((0x5AD43FB7u, "WINTER HEAT 4P", 4, 2, 1, "untested"), (g.MatchId, g.Title, g.Seats, g.MinPlayers, g.PerSaturn, g.Hardware));
        var p = Assert.Single(g.Patches);
        Assert.Equal("https://raw.githubusercontent.com/likeagfeld/Aether/AO/online/aether/patches/SBWH4.bps", p.Url);
        Assert.Equal((Bps.Crc(Bp.AsSpan(0, Bp.Length - 4)), Bps.Crc(Src), (long)Src.Length, Bps.Crc(Tgt), (long)Tgt.Length),
                     (p.PatchCrc, p.SourceCrc, p.SourceSize, p.TargetCrc, p.TargetSize));
        Assert.Equal("Winter Heat (USA) (Track 01).bin", p.File);
        var b = Assert.Single(g.Base);
        Assert.Equal(("Winter Heat (USA)", (long)Src.Length, (uint?)Bps.Crc(Src)), (b.Redump, b.Track01Size, b.Track01Crc));
        Assert.Equal(("MK-81129", "U"), (b.Product, b.Region));       // the retail disc's IP.BIN (R11's feed b167b9c): covers and names
        Assert.Equal(Hex(MD5.HashData(Tgt)), g.TargetMd5);
        Assert.Equal(2, g.Tracks!.Count);
        Assert.Equal("Winter Heat (Aether)", g.DisplayName);     // the feed's display_name rides on the game
        // offline: the kept feed and patch, nothing fetched
        var off = new FakeHttp(_ => throw new HttpRequestException("offline"));
        var kept = await AetherFeed.LoadAsync(new HttpClient(off), t.Dir);
        Assert.Equal("cache", kept.Origin);
        Assert.Equal(p, Assert.Single(Assert.Single(kept.Games).Patches));
        Assert.Equal(Bp, AetherFeed.KeptPatch(t.Dir, Assert.Single(kept.Games)));
    }

    [Fact]
    public async Task A_patch_whose_sha256_is_not_the_feeds_is_left_out_with_a_note()
    {
        using var t = new TempCard();
        var got = await AetherFeed.LoadAsync(new HttpClient(Web(Feed(new string('0', 64)), Bp)), t.Dir);
        Assert.Empty(got.Games);
        Assert.Contains(got.Notes, n => n.Contains("sha256", StringComparison.Ordinal));
    }

    [Fact]
    public async Task Offline_with_nothing_kept_is_an_empty_list()
    {
        using var t = new TempCard();
        var got = await AetherFeed.LoadAsync(new HttpClient(new FakeHttp(_ => throw new HttpRequestException("offline"))), t.Dir);
        Assert.Empty(got.Games);
        Assert.Equal("none", got.Origin);
    }
    [Fact]
    public async Task LoadKept_reads_the_kept_feed_and_patches_with_no_network()
    {
        using var t = new TempCard();
        Assert.Equal(("none", 0), (AetherFeed.LoadKept(t.Dir).Origin, AetherFeed.LoadKept(t.Dir).Games.Count));
        await AetherFeed.LoadAsync(new HttpClient(Web(Feed(Hex(SHA256.HashData(Bp))), Bp)), t.Dir);
        var kept = AetherFeed.LoadKept(t.Dir);
        Assert.Equal("cache", kept.Origin);
        Assert.Equal(("WINTER HEAT 4P", "untested"), (Assert.Single(kept.Games).Title, kept.Games[0].Hardware));
    }

    [Fact]
    public async Task A_feed_games_patch_is_the_kept_one_offline_else_downloaded_sha256_checked_and_kept()
    {
        using var t = new TempCard();
        var g = Assert.Single((await AetherFeed.LoadAsync(new HttpClient(Web(Feed(Hex(SHA256.HashData(Bp))), Bp)), t.Dir)).Games);
        var src = PatchSources.Feed(t.Dir);
        var off = new FakeHttp(_ => throw new HttpRequestException("offline"));
        Assert.Equal(Bp, (await OnlinePatcher.GetPatchAsync(new HttpClient(off), g, g.Patches[0], src)).Bps);    // kept: no network
        Assert.Empty(off.Asked);
        File.Delete(Path.Combine(t.Dir, AetherFeed.PatchDir, g.PatchSha256 + ".bps"));
        var web = Web("{}", Bp);
        Assert.Equal(Bp, (await OnlinePatcher.GetPatchAsync(new HttpClient(web), g, g.Patches[0], src)).Bps);
        Assert.Equal([g.Patches[0].Url], web.Asked);
        Assert.Equal(Bp, AetherFeed.KeptPatch(t.Dir, g));
        // the right CRCs but not the feed's sha256 (another writer's bytes for the same patch): refused, not kept
        File.Delete(Path.Combine(t.Dir, AetherFeed.PatchDir, g.PatchSha256 + ".bps"));
        var other = g with { PatchSha256 = new string('0', 64) };
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.GetPatchAsync(new HttpClient(Web("{}", Bp)), other, other.Patches[0], src));
        Assert.Contains("the downloaded patch is damaged", e.Message, StringComparison.Ordinal);
        Assert.Empty(Directory.EnumerateFiles(Path.Combine(t.Dir, AetherFeed.PatchDir)));
    }
    // Defence in depth (2026-12-11): a disc the vendored switchboard's games.json does not call lockstep (a relay disc once,
    // the Diagnostics Tool today) is never offered, whatever the feed's aether_ready says; R11's flag decides the rest.
    [Fact]
    public async Task A_disc_that_is_no_lockstep_game_is_never_offered_whatever_the_feed_says()
    {
        using var t = new TempCard();
        string feed = Feed(Hex(SHA256.HashData(Bp))).Replace("SBWH4", "SBLINK");
        Assert.Contains("SBLINK", feed);
        Assert.Equal("none", SwitchboardManifest.Embedded.Discs.First(d => d.Disc == "SBLINK").Method);
        var got = await AetherFeed.LoadAsync(new HttpClient(Web(feed, Bp)), t.Dir);
        Assert.Empty(got.Games);
        Assert.Contains(got.Notes, n => n.StartsWith("SBLINK", StringComparison.Ordinal) && n.Contains("not offered", StringComparison.Ordinal));
    }

    [Fact]
    public async Task A_rebuilt_games_earlier_ids_are_remembered_from_the_feeds_this_app_has_read()
    {
        using var t = new TempCard();
        string feed = Feed(Hex(SHA256.HashData(Bp)));
        await AetherFeed.LoadAsync(new HttpClient(Web(feed.Replace("5AD43FB7", "0000AAAA"), Bp)), t.Dir);
        File.Delete(Path.Combine(t.Dir, OnlineRetired.SeenName));            // an app from before the file: its kept feed is read
        await AetherFeed.LoadAsync(new HttpClient(Web(feed.Replace("5AD43FB7", "0000BBBB"), Bp)), t.Dir);
        var g = Assert.Single((await AetherFeed.LoadAsync(new HttpClient(Web(feed.Replace("5AD43FB7", "0000CCCC"), Bp)), t.Dir)).Games);
        Assert.Equal([0xBBBBu, 0xAAAAu, 0x7D2AEB53u, 0xC8377E6Eu, 0x7CF192AFu, 0x06AAC79Eu, 0x5AD43FB7u], g.RetiredIds!);   // newest first, this build's own games.json, its list
        Assert.Equal(g.RetiredIds, Assert.Single(AetherFeed.LoadKept(t.Dir).Games).RetiredIds);
    }
}
