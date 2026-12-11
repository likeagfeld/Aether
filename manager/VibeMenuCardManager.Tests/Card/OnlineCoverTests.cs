// Aether Card Manager, GPL-3.0-or-later.
// An Aether Online game's cover by its base disc's Redump name (tools/omsat/coverpack.py list_names, the same names):
// Gungriffon II (Japan) is T-4511G, which GAMES.DB titles "Gungriffon II (Taisen Cable Doukonban)" (the link-cable box of
// the same disc), so the cover zip's by-title lookup missed and the card got a generated title card.
using System.IO.Compression;
using System.Text.Json.Nodes;
using VibeMenuCardManager.Core.Art;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Online;

using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Card;

public class OnlineCoverTests
{
    static string GgList(string redump) => $$"""
        {"version":1,"games":[{"match_id":"C8B76425","title":"GUNGRIFFON II 2P","seats":2,"min_players":2,"per_saturn":1,
         "folder":"Gungriffon II 2P (Japan)","base":[{"product":"T-4511G","region":"J","version":"V1.001","redump":"{{redump}}"}]}]}
        """;

    static JsonArray PerTitle(OnlineGames games)
    {
        using var t = new TempCard();
        string card = Path.Combine(t.Dir, "card");
        var sid = SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-4511G", ["area"] = "J", ["title"] = "GUNGRIFFON 2", ["device"] = "CD-1/1" });
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "Gungriffon II 2P (Japan)"), "Gungriffon II 2P (Japan)",
                               0xC8B76425, "GUNGRIFFON II 2P", ip: [.. sid, .. new byte[2048 - sid.Length]]);
        string zip = Path.Combine(t.Dir, "covers.zip");
        using (var z = ZipFile.Open(zip, ZipArchiveMode.Create))
        {
            var png = CoverEncoder.EncodePng(new RgbaImage(8, 8, [.. Enumerable.Repeat((byte)200, 8 * 8 * 4)]));
            using var s = z.CreateEntry("Covers/JAPAN/Gungriffon II (Japan).png").Open();
            s.Write(png);
        }
        var db = GamesDb.Write([new GameRecord { Key = "T-4510G", TitleEn = "Gungriffon II", RegionFlags = 1 },
                                new GameRecord { Key = "T-4511G", TitleEn = "Gungriffon II (Taisen Cable Doukonban)", RegionFlags = 1 }],
                               [], new Dictionary<string, string>(), 20261203);
        var r = CardBuilder.Build(card, 20261203, new BuildOptions(db, new Dictionary<string, string>(), CoversZip: zip,
            Remote: new RemoteArt(Path.Combine(t.Dir, "cache"), download: false), Compat: false, OnlineGames: games));
        return r.Report["per_title"]!.AsArray();
    }

    [Fact]
    public void A_list_games_base_disc_finds_its_cover_by_its_redump_name()
    {
        var hit = PerTitle(ListFixture.Parse(GgList("Gungriffon II (Japan)"), "test")!).Single()!;
        Assert.Equal("T-4511G", (string?)hit["key"]);
        Assert.Equal("coverproject (by title)", (string?)hit["source"]);
        Assert.Equal("Covers/JAPAN/Gungriffon II (Japan).png", (string?)hit["file"]);
        var miss = PerTitle(ListFixture.Parse(GgList("Not On The Zip (Japan)"), "test")!).Single()!;   // the old way: no cover
        Assert.NotEqual("Covers/JAPAN/Gungriffon II (Japan).png", (string?)miss["file"]);
    }
}
