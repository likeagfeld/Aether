// Aether Card Manager, GPL-3.0-or-later.
// /aether/ONLINE.IDX: the card's AetherOnlineGames/ discs (R11's switchboard discs, made by mkonline.py) as tools/omsat/online_idx.py
// writes them, read with AetherOnlineGames/sbhelper's read_disc rule. The fixture disc is AetherOnlineGames/sbhelper/tests/test_games.py's
// make_disc: a MODE1/2352 Track 01 whose ISO9660 holds XBAND/XBAND.BIN = an image (with its own "FDP2" string) + the
// payload + the library, IP and FLD_KNL it sizes.
using System.Buffers.Binary;
using System.Diagnostics;
using System.Text;
using System.Text.Json;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;

using VibeMenuCardManager.Tests.Online;

namespace VibeMenuCardManager.Tests.Card;

public static class OnlineDiscFixture
{
    const int Sector = 2352, User = 2048;
    static readonly byte[] Sync = [0x00, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0x00];

    static byte[] Rec(string name, int lba, int size, bool dir)
    {
        var n = Encoding.ASCII.GetBytes(name);
        var r = new byte[33 + n.Length + (n.Length + 1) % 2];
        r[0] = (byte)r.Length;
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(2), (uint)lba);
        BinaryPrimitives.WriteUInt32BigEndian(r.AsSpan(6), (uint)lba);
        BinaryPrimitives.WriteUInt32LittleEndian(r.AsSpan(10), (uint)size);
        BinaryPrimitives.WriteUInt32BigEndian(r.AsSpan(14), (uint)size);
        r[25] = (byte)(dir ? 2 : 0);
        r[32] = (byte)n.Length;
        n.CopyTo(r, 33);
        return r;
    }

    static byte[] Pad4(byte[] b) => [.. b, .. new byte[(4 - b.Length % 4) % 4]];

    /// <summary>A switchboard disc at folder/stem.cue. magic FDP2 / FDP3 (+4 mailbox bytes) / FDP4 (+24) / FDP5 (+24 and a 38-byte default, padded);
    /// ip: the Track 01 sector 0 (a System ID), else zeros; own: the image under our own boot names (AETHER/SB.BIN); front, image: its folder and file by name.
    /// retailFront: the retail game's own older front-end folder is on the disc as well, its file without a payload (Saturn Bomberman).</summary>
    public static string Make(string folder, string stem, uint matchId, string title, bool payload = true,
                              string trackMode = "MODE1/2352", string magic = "FDP2", byte[]? ip = null, bool cover = false,
                              bool own = false, string? front = null, string? image = null, bool retailFront = false)
    {
        Directory.CreateDirectory(folder);
        front ??= own ? "AETHER" : "XBAND";
        image ??= own ? "SB.BIN" : "XBAND.BIN";
        byte[] sb = [.. new byte[100], .. "FDP2"u8.ToArray(), .. Enumerable.Repeat((byte)0x11, 300)];
        byte[] lib = [.. Enumerable.Repeat((byte)'L', 1001)], ipf = [.. Enumerable.Repeat((byte)'I', 0x200)], fld = [.. Enumerable.Repeat((byte)'F', 77)];
        var blob = new List<byte>(Pad4(sb));
        if (payload)
        {
            var p = new byte[216];
            Encoding.ASCII.GetBytes(magic).CopyTo(p, 0);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(4), 0x10004);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(8), matchId);
            BinaryPrimitives.WriteUInt16BigEndian(p.AsSpan(12), 7);
            var t = Encoding.ASCII.GetBytes(title);
            t.AsSpan(0, Math.Min(31, t.Length)).CopyTo(p.AsSpan(16));
            "#121#"u8.CopyTo(p.AsSpan(48));
            "#021#"u8.CopyTo(p.AsSpan(72));
            "SATURN-IO"u8.CopyTo(p.AsSpan(192));
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(204), (uint)lib.Length);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(208), (uint)ipf.Length);
            BinaryPrimitives.WriteUInt32BigEndian(p.AsSpan(212), (uint)fld.Length);
            blob.AddRange(p);
            if (magic == "FDP3") blob.AddRange(new byte[] { 0x06, 0x00, 0x3F, 0xFC });
            if (magic == "FDP4") blob.AddRange(new byte[24]);
            if (magic == "FDP5") blob.AddRange([.. new byte[23], 38, .. new byte[40]]);
        }
        blob.AddRange(Pad4(lib));
        blob.AddRange(Pad4(ipf));
        blob.AddRange(Pad4(fld));
        const int dataLba = 20;
        var sectors = new Dictionary<int, byte[]>();
        int coverLba = dataLba + (blob.Count + User - 1) / User + 1;
        byte[] root = [.. Rec("\0", 18, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec(front, 19, 2048, true),
                       .. (retailFront ? Rec("XBAND", 17, 2048, true) : []),
                       .. Rec("FLD_KNL.BIN;1", dataLba, 77, false), .. (cover ? Rec("COVER.BIN;1", coverLba, Core.Online.LiteCover.Size, false) : [])];
        byte[] xdir = [.. Rec("\0", 19, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec(image + ";1", dataLba, blob.Count, false)];
        var pvd = new byte[2048];
        pvd[0] = 1; "CD001"u8.CopyTo(pvd.AsSpan(1)); pvd[6] = 1;
        Rec("\0", 18, 2048, true).CopyTo(pvd, 156);
        if (ip != null) sectors[0] = ip;
        sectors[16] = pvd; sectors[18] = root; sectors[19] = xdir;
        if (retailFront) sectors[17] = [.. Rec("\0", 17, 2048, true), .. Rec("\u0001", 18, 2048, true), .. Rec("XBAND.BIN;1", 17, 64, false)];
        var b = blob.ToArray();
        for (int k = 0; k < b.Length; k += User) sectors[dataLba + k / User] = b[k..Math.Min(b.Length, k + User)];
        int n = Math.Max(sectors.Keys.Max() + 2, cover ? coverLba + Core.Online.LiteCover.Sectors + 1 : 0);
        string bin = stem + " SWITCHBOARD (Track 01).bin";
        using (var f = File.Create(Path.Combine(folder, bin)))
            for (int lba = 0; lba < n; lba++)
            {
                var s = new byte[Sector];
                Sync.CopyTo(s, 0);
                s[15] = 1;      // MODE1
                if (sectors.TryGetValue(lba, out var u)) u.CopyTo(s, 16);
                if (cover && lba >= coverLba && lba < coverLba + Core.Online.LiteCover.Sectors) s = Mode1Sector.Build(lba, new byte[User]);   // as mkdisc.py writes it
                f.Write(s);
            }
        string cue = Path.Combine(folder, stem + ".cue");
        File.WriteAllText(cue, $"FILE \"{bin}\" BINARY\r\n  TRACK 01 {trackMode}\r\n    INDEX 01 00:00:00\r\n" +
                               $"FILE \"{stem} (Track 02).bin\" BINARY\r\n  TRACK 02 AUDIO\r\n");
        return cue;
    }
}

public class OnlineIndexTests
{
    static string Idx(string card) => Path.Combine(card, "aether", OnlineIndex.Name);

    static string NewCard(TempCard t)
    {
        string card = Path.Combine(t.Dir, "card");
        Directory.CreateDirectory(Path.Combine(card, "aether"));
        return card;
    }

    [Fact]
    public void A_disc_reads_its_match_id_and_title_from_the_payload()
    {
        using var t = new TempCard();
        foreach (var (magic, id) in new[] { ("FDP2", 0xE5C67C32u), ("FDP3", 0x0000ABCDu), ("FDP4", 0x12345678u) })
        {
            string cue = OnlineDiscFixture.Make(Path.Combine(t.Dir, magic), "SBBOMB", id, "SATURN BOMBERMAN", magic: magic);
            Assert.Equal((id, "SATURN BOMBERMAN"), OnlineIndex.ReadDisc(cue));
        }
    }

    [Fact]
    public void A_hidden_folder_is_not_listed()
    {   // 2026-12-10 (the AETHER card): card swaps' backups ("/AetherOnlineGames/.Saturn Bomberman (USA).bak-20261203")
        // were listed with their old match ids; a "."-prefixed folder and all below it is hidden (online_idx.py, the same)
        using var t = new TempCard();
        string card = NewCard(t);
        string on = Path.Combine(card, "AetherOnlineGames");
        OnlineDiscFixture.Make(Path.Combine(on, "SBBOMB"), "SBBOMB", 0x20EB4DDD, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(on, ".Saturn Bomberman (USA).bak-20261203"), "SBBOMB", 0x885D2558, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(on, "Sub", ".old", "Deeper"), "SBWH4", 0x32EDF8AD, "WINTER HEAT 4P");
        Assert.Equal(["20EB4DDD"], OnlineIndex.Lines(card).Select(l => l.Split(' ')[0]));
        Assert.DoesNotContain(OnlineIndex.Unlisted(card), f => f.Contains("/.", StringComparison.Ordinal));
    }

    [Fact]
    public void One_line_per_disc_in_the_menus_format()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDH"), "SBDH", 0xA007FED9, "DIE HARD ARCADE");
        var written = OnlineIndex.Write(card);
        byte[] want = Encoding.ASCII.GetBytes("E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n" +
                                              "A007FED9 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE\n");
        Assert.Equal(want, File.ReadAllBytes(Idx(card)));
        Assert.Equal(2, written.Count);
    }

    [Fact]
    public void Every_disc_is_written_however_many()
    {   // the menu streams the file (onidx.c): no cap on the discs
        using var t = new TempCard();
        string card = NewCard(t);
        for (int i = 0; i < 12; i++)
            OnlineDiscFixture.Make(Path.Combine(card, "aetheronlinegames", $"G{i:D2}"), $"G{i:D2}", 0x100u + (uint)i, $"GAME {i}");
        var written = OnlineIndex.Write(card);
        var lines = File.ReadAllText(Idx(card), Encoding.ASCII).Split('\n', StringSplitOptions.RemoveEmptyEntries);
        Assert.Equal(12, lines.Length);
        Assert.Equal(12, written.Count);
        Assert.Equal("00000100 2 2 1 aetheronlinegames/G00/\tGAME 0", lines[0]);
        Assert.Equal("0000010B 2 2 1 aetheronlinegames/G11/\tGAME 11", lines[11]);
    }

    [Fact]
    public void The_most_specific_title_key_wins()
    {   // R11's lockstep discs go by their base game (WINTER HEAT 4P: 4). The four Withdrawn ports (KERIOTOSSE 4P among them) get no line at all
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "K2"), "K2", 0x15899F14, "KERIOTOSSE");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "K4"), "K4", 0x59224F10, "KERIOTOSSE 4P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "W1"), "W1", 0x1, "WINTER HEAT");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "W2"), "W2", 0x2, "WINTER HEAT 4P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "X1"), "X1", 0x3, "DIE HARD ARCADE 2P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "X2"), "X2", 0x4, "GUNGRIFFON II 2P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "X3"), "X3", 0x5, "WARCRAFT II 2P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "X4"), "X4", 0x093B70B6, "THREE DIRTY DWARVES 3P");
        Assert.Equal(["15899F14 4 2 1 AetherOnlineGames/K2/\tKERIOTOSSE\n",
                      "00000001 4 2 1 AetherOnlineGames/W1/\tWINTER HEAT\n", "00000002 4 2 1 AetherOnlineGames/W2/\tWINTER HEAT 4P\n",
                      "00000003 2 2 1 AetherOnlineGames/X1/\tDIE HARD ARCADE 2P\n"],
                     OnlineIndex.Lines(card));
        var k4 = OnlineIndex.Rules.Single(x => x.Key == "KERIOTOSSE 4P");                 // kept for the re-port
        Assert.Equal((4, 2, 1), (k4.Seats, k4.Min, k4.Per));
        // nor is one "unlisted" (no ONLINE.IDX yet: every other disc is), so a card that keeps their folders never asks for a Save
        Assert.Equal(["AetherOnlineGames/K2/", "AetherOnlineGames/W1/", "AetherOnlineGames/W2/", "AetherOnlineGames/X1/"],
                     OnlineIndex.Unlisted(card).Order(StringComparer.Ordinal));
        Assert.DoesNotContain(OnlineIndex.Rules, r => r.Key.Contains("HARD XBAND") || r.Key.Contains("HEAT XBAND") ||
                                                      r.Key == "WARCRAFT II XBAND" || r.Key == "GUNGRIFFON II XBAND");   // R11's lockstep discs replace them
        foreach (var k in new[] { "WARCRAFT II 2P", "GUNGRIFFON II 2P" })
        {
            var r = OnlineIndex.Rules.Single(x => x.Key == k);
            Assert.Equal((2, 2, 1), (r.Seats, r.Min, r.Per));
        }
    }

    [Fact]
    public void With_no_games_list_every_offered_game_keeps_its_seats()
    {   // the built-in table against the feed in the tree: a game missing from it would get two seats
        using var feed = System.Text.Json.JsonDocument.Parse(File.ReadAllText(Repo.P("online/aether/games.json")));
        var ready = feed.RootElement.GetProperty("games").EnumerateArray()
                        .Where(g => g.TryGetProperty("aether_ready", out var r) && r.ValueKind == System.Text.Json.JsonValueKind.True).ToList();
        Assert.True(ready.Count > 10);
        using var t = new TempCard();
        string card = NewCard(t);
        var want = new List<string>();
        foreach (var (g, i) in ready.Select((g, i) => (g, i)))
        {
            OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", $"G{i:D2}"), $"G{i:D2}", (uint)(0x100 + i), g.GetProperty("title").GetString()!);
            want.Add($"{0x100 + i:X8} {g.GetProperty("seats").GetInt32()} {g.GetProperty("min_players").GetInt32()} {g.GetProperty("players_per_saturn").GetInt32()}");
        }
        Assert.Equal(want, OnlineIndex.Lines(card).Select(l => string.Join(' ', l.Split(' ')[..4])));
    }

    /// <summary>The card's library (LIBRARY.IDX, GAMES.DB) as a build leaves it, for the online discs below</summary>
    static void Library(string card)
    {
        GameRecord R(string key, string title) => new() { Key = key, TitleEn = title };
        File.WriteAllBytes(Path.Combine(card, "aether", "GAMES.DB"), GamesDb.Write(
            [R("MK-81804", "Die Hard Arcade"), R("T-30306G", "Keriotosse!"), R("MK-81070", "Saturn Bomberman")], [],
            new Dictionary<string, string> { ["MK-81070-50"] = "MK-81070" }, 20261202));
        File.WriteAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX"), LibraryIndex.Write(
            [new LibEntry("AetherOnlineGames/SBDH/SBDH.cue", "MK-81804"), new LibEntry("AetherOnlineGames/K4/K4.cue", "T-30306G"),
             new LibEntry("AetherOnlineGames/sbbomb/SBBOMB.cue", "MK-81070-50"),
             new LibEntry("AetherOnlineGames/MINE/MINE.cue", "MK-81804", TitleOverride: "My Die Hard")],
            [new LibFolder("AetherOnlineGames", 0)], 1, 20261202));
    }

    /// <summary>A line's title: the disc's own (payload) title, which the helper matches by (MY_GAMES), else the games
    /// list's name for the disc's match id, else the library's name. R11's live test (switchboard issue 8): the list's
    /// "Die Hard Arcade" put Die Hard on the relay path; the helper keys its lockstep entry "DIE HARD ARCADE 2P". And
    /// (Aether issue 5) his Death Tank disc is "DEATH TANK ZWEI", not the library's Duke Nukem 3D.</summary>
    [Fact]
    public void Each_disc_shows_its_own_title_then_the_lists_name_then_the_librarys()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        var duke = SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "T-6001H", ["area"] = "U", ["title"] = "DUKE NUKEM 3D", ["device"] = "CD-1/1" });
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDH"), "SBDH", 0xA007FED9, "DIE HARD ARCADE 2P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTANK"), "SBTANK", 0x543DEA01, "DEATH TANK ZWEI",
                               ip: [.. duke, .. new byte[2048 - duke.Length]]);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "K4"), "K4", 0x59224F10, "");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "BARE"), "BARE", 0x8, "");
        Library(card);
        File.WriteAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX"), LibraryIndex.Write(
            [new LibEntry("AetherOnlineGames/SBDH/SBDH.cue", "MK-81804"), new LibEntry("AetherOnlineGames/K4/K4.cue", "T-30306G"),
             new LibEntry("AetherOnlineGames/SBTANK/SBTANK.cue", "MK-81804", TitleOverride: "Duke Nukem 3D")],
            [new LibFolder("AetherOnlineGames", 0)], 1, 20261203));
        var games = ListFixture.Parse("""
            {"version":1,"games":[{"match_id":"A007FED9","title":"DIE HARD ARCADE 2P","name":"Die Hard Arcade","seats":2,
             "min_players":2,"per_saturn":1,"folder":"SBDH"},
             {"match_id":"00000008","title":"BARE","name":"Bare Game","seats":2,"min_players":2,"per_saturn":1,"folder":"BARE"}]}
            """, "test")!;
        Assert.Equal(["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game\n",              // no title of its own: the list's name
                      "59224F10 2 2 1 AetherOnlineGames/K4/\tKeriotosse!\n",              // no title, not listed: the library's (rules: none)
                      "A007FED9 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE 2P\tDie Hard Arcade\n",   // its own; players see the list's
                      "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\n"],     // its own title, not Duke Nukem 3D
                     OnlineIndex.Lines(card, games));
        Assert.Contains("A007FED9 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE 2P\n", OnlineIndex.Lines(card));   // not in the bundled list
        Assert.Contains("00000008 2 2 1 AetherOnlineGames/BARE/\t\n", OnlineIndex.Lines(card));                     // nothing to show
    }

    /// <summary>The third column, what players see: the list's name without its region, left out when there is none or it
    /// equals the title (online_idx.py's test the same).</summary>
    [Fact]
    public void The_display_column_is_the_list_name_without_its_region()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "BARE"), "BARE", 0x8, "");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDH"), "SBDH", 0xA007FED9, "DIE HARD ARCADE 2P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTANK"), "SBTANK", 0x543DEA01, "DEATH TANK ZWEI");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBX"), "SBX", 0x7, "SAME");
        var games = ListFixture.Parse("""
            {"version":1,"games":[
             {"match_id":"543DEA01","title":"DEATH TANK","name":"Death Tank Zwei (Japan)","seats":7,"min_players":2,"per_saturn":1,"folder":"SBTANK"},
             {"match_id":"00000008","title":"BARE","name":"Bare Game (USA) (Rev 1)","seats":2,"min_players":2,"per_saturn":1,"folder":"BARE"},
             {"match_id":"00000007","title":"SAME","name":"SAME","seats":2,"min_players":2,"per_saturn":1,"folder":"SBX"}]}
            """, "test")!;
        Assert.Equal(["00000008 2 2 1 AetherOnlineGames/BARE/\tBare Game (USA) (Rev 1)\tBare Game\n",   // no title: the list's
                      "A007FED9 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE 2P\n",                   // not listed: none
                      "543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\tDeath Tank Zwei\n",
                      "00000007 2 2 1 AetherOnlineGames/SBX/\tSAME\n"],                                  // equals the title: none
                     OnlineIndex.Lines(card, games));
        Assert.Equal(["Touge King The Spirits", "WarCraft II: The Dark Saga", "", "A (B) C"],
                     new[] { "Touge King The Spirits (Japan)", "WarCraft II: The Dark Saga", "(USA)", "A (B) C (USA)" }.Select(OnlineIndex.Display));
    }

    /// <summary>R11's card (switchboard issue 8): 543DEA01 showed "Duke Nukem 3D", ACDC7656 "Sega Rally Championship
    /// Plus". No off-by-one: the library keys a disc by its system IP (Death Tank Zwei's is Duke Nukem 3D's, the Touge
    /// H11 build's Sega Rally's GS-9116), and a writer that put the library's name first showed those. Adjacent
    /// library entries, each its own; the payload title first (online_idx.py's test the same).</summary>
    [Fact]
    public void A_disc_keyed_to_another_game_keeps_its_own_title()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTANK"), "SBTANK", 0x543DEA01, "DEATH TANK ZWEI");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTOUGE"), "SBTOUGE", 0xACDC7656, "TOUGE KING H11");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBZ"), "SBZ", 0x9, "");
        GameRecord R(string key, string title) => new() { Key = key, TitleEn = title };
        File.WriteAllBytes(Path.Combine(card, "aether", "GAMES.DB"), GamesDb.Write(
            [R("GS-9116", "Sega Rally Championship Plus"), R("T-6001H", "Duke Nukem 3D"), R("T-14401G", "Touge King The Spirits")],
            [], new Dictionary<string, string>(), 20261203));
        File.WriteAllBytes(Path.Combine(card, "aether", "LIBRARY.IDX"), LibraryIndex.Write(
            [new LibEntry("AetherOnlineGames/SBTANK/SBTANK.cue", "T-6001H"), new LibEntry("AetherOnlineGames/SBTOUGE/SBTOUGE.cue", "GS-9116"),
             new LibEntry("AetherOnlineGames/SBZ/SBZ.cue", "T-14401G")],
            [new LibFolder("AetherOnlineGames", 0)], 1, 20261203));
        Assert.Equal(["543DEA01 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK ZWEI\n",
                      "ACDC7656 2 2 1 AetherOnlineGames/SBTOUGE/\tTOUGE KING H11\n",
                      "00000009 2 2 1 AetherOnlineGames/SBZ/\tTouge King The Spirits\n"],     // no title: its own entry's name
                     OnlineIndex.Lines(card, ListFixture.Parse("""{"version":1,"games":[]}""", "test")!));
    }

    [Fact]
    public void Every_build_writes_the_terms_the_menu_reads()
    {   // ONLINE.BIN keeps the help terms' lines out of its 52 KB: /aether/TERMS.TXT, menu/src/onterms.txt byte for byte
        Assert.Equal(File.ReadAllBytes(Repo.P("menu/src/onterms.txt")), OnlineIndex.Terms);
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineIndex.Write(card);                                       // no online discs: the terms all the same
        Assert.Equal(OnlineIndex.Terms, File.ReadAllBytes(Path.Combine(card, "aether", "TERMS.TXT")));
        Assert.False(File.Exists(Idx(card)));
    }

    [Fact]
    public void Long_folder_names_and_titles_are_written_whole()
    {   // no byte cap and nothing shortened (each line: 9 + 6 + "AetherOnlineGames/" 18 + 121 + 1 + 1 + 31 + 1 = 188 B)
        using var t = new TempCard();
        string card = NewCard(t);
        string longDir = new('D', 120);
        for (int i = 0; i < 5; i++)
            OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", longDir + i), "X", 0x200u + (uint)i, new string((char)('A' + i), 31));
        OnlineIndex.Write(card);
        var b = File.ReadAllBytes(Idx(card));
        Assert.Equal(5 * 188, b.Length);
        Assert.Equal((byte)'\n', b[^1]);
        Assert.Equal(5, b.Count(x => x == (byte)'\n'));
        Assert.EndsWith($"AetherOnlineGames/{longDir}4/\t{new string('E', 31)}\n", Encoding.ASCII.GetString(b));
    }

    [Fact]
    public void A_disc_with_no_payload_or_another_track_mode_is_skipped()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "A"), "A", 0x1, "PLAIN", payload: false);
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "B"), "B", 0x2, "RAW", trackMode: "MODE2/2352");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "C"), "C", 0x3, "GOOD");
        OnlineIndex.Write(card);
        Assert.Equal("00000003 2 2 1 AetherOnlineGames/C/\tGOOD\n", File.ReadAllText(Idx(card), Encoding.ASCII));
    }

    [Fact]
    public void No_online_discs_means_no_file_and_a_stale_one_goes()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        File.WriteAllText(Idx(card), "DEADBEEF 2 2 1 AetherOnlineGames/OLD/\tOLD\n");
        Assert.Empty(OnlineIndex.Write(card));
        Assert.False(File.Exists(Idx(card)));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "A"), "A", 0x1, "PLAIN", payload: false);
        Assert.Empty(OnlineIndex.Write(card));
        Assert.False(File.Exists(Idx(card)));
        Assert.Null(OnlineIndex.Build(card));
    }

    [Fact]
    public void A_card_build_writes_it_and_removes_a_stale_one()
    {
        using var t = new TempCard();
        t.Realize(JsonDocument.Parse(File.ReadAllText(BuildCheck.Case("card.json"))).RootElement);
        string card = Path.Combine(t.Dir, "card");
        string release = ReleaseFixture.Make(Path.Combine(t.Dir, "release"));
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        var opts = new PipelineOptions(release, BuildCheck.Case("covers.zip"), BuildCheck.Case("art_cache"));
        var r = CardPipeline.Run(card, opts, 20261202, null, "a");
        Assert.Equal("E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.Equal(["E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n"], r.Online);
        Directory.Delete(Path.Combine(card, "AetherOnlineGames"), recursive: true);
        CardPipeline.Run(card, opts, 20261202, null, "b");
        Assert.False(File.Exists(Idx(card)));
    }

    /// <summary>Characterization (passes without any ONLINE.IDX code): an online disc keeps its source disc's IP.BIN
    /// (mkdisc.py rewrites only XBAND.BIN's extent and record; mkbomb.py only the IP's first-read address and jump
    /// literal), so the card scan gives it the base game's key -- the same key, and so the same ART.PAK cover, as a
    /// retail copy of the game.</summary>
    [Fact]
    public void An_online_disc_scans_to_its_base_games_key()
    {
        using var t = new TempCard();
        string card = Path.Combine(t.Dir, "card");
        var sid = SystemIdReader.Make(new Dictionary<string, string>
            { ["product"] = "GS-9001", ["area"] = "JTUE", ["title"] = "DAYTONA USA", ["device"] = "CD-1/1" });
        byte[] ipSector = [.. sid, .. new byte[2048 - sid.Length]];
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDAY"), "SBDAY", 0x77, "DAYTONA USA", ip: ipSector);
        Directory.CreateDirectory(Path.Combine(card, "Racing", "Daytona"));
        File.WriteAllBytes(Path.Combine(card, "Racing", "Daytona", "Daytona USA.iso"), ipSector);
        var db = GamesDb.Read(File.ReadAllBytes(BuildCheck.Case("GAMES.DB")));
        var res = CardScanner.Scan(new FsSource(card), db.Records.Select(x => x.Key), db.Aliases, 20261202);
        var online = res.Entries.Single(e => e.Path == "AetherOnlineGames/SBDAY/SBDAY.cue");
        var retail = res.Entries.Single(e => e.Path == "Racing/Daytona/Daytona USA.iso");
        Assert.Equal("GS-9001", online.Key);
        Assert.Equal(retail.Key, online.Key);
    }

    /// <summary>Byte-identical to tools/omsat/online_idx.py on the same card (when Python is on this machine).</summary>
    [SkippableFact]
    public void The_python_writer_and_this_one_agree()
    {
        using var t = new TempCard();
        string card = NewCard(t);
        using var feed = JsonDocument.Parse(File.ReadAllText(Repo.P("online/games.json")));
        string listed = feed.RootElement.GetProperty("discs").EnumerateArray().Single(d => d.GetProperty("disc").GetString() == "SBDHL").GetProperty("match_id").GetString()!;
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBBOMB"), "SBBOMB", 0xE5C67C32, "SATURN BOMBERMAN");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "sbgh"), "SBGH", 0x1DC88C5E, "GUARDIAN HEROES", magic: "FDP3");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTANK"), "SBTANK", 0xC667E8AA, "DEATH TANK", magic: "FDP4");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "Nested", "SBKERIO"), "SBKERIO", 0xEB1BE3FF, "KERIOTOSSE");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "Nested", "SBKERIO4"), "SBKERIO4", 0x59224F10, "KERIOTOSSE 4P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBWHX"), "SBWHX", 0x3FF25F23, "WINTER HEAT 4P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBTDD"), "SBTDD", 0x093B70B6, "THREE DIRTY DWARVES 3P");
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "SBDH"), "SBDH", Convert.ToUInt32(listed, 16), "DIE HARD ARCADE 2P");   // in the list: still its own title
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "K4"), "K4", 0x12, "");                     // no title: the library's
        OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", "NOPAY"), "NOPAY", 0x5, "NONE", payload: false);
        for (int i = 0; i < 4; i++)     // past the old five discs and 319 bytes, with long folder names
            OnlineDiscFixture.Make(Path.Combine(card, "AetherOnlineGames", new string('L', 100) + i), "L", 0x300u + (uint)i, $"LONG GAME TITLE NUMBER {i}");
        Library(card);                  // the library's names, read by both
        ProcessStartInfo psi = new("python", ["-m", "omsat.online_idx", card, "--no-feed"])     // both with no feed (no network in a test)
            { WorkingDirectory = Repo.P("tools"), RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false };
        Process? p = null;
        try { p = Process.Start(psi); } catch (System.ComponentModel.Win32Exception) { }
        Skip.If(p == null, "python is not on this machine");
        string outp = p!.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
        p.WaitForExit();
        // ONLINE.IDX is written; its ONLINE.MAN is refused (exit 1): no fake disc's Track 01 is the pin's (OnlineManifestTests)
        Assert.True(p.ExitCode == 1 && outp.Contains("ONLINE.MAN not written: no disc's Track 01", StringComparison.Ordinal), outp);
        var py = File.ReadAllBytes(Idx(card));
        Assert.Equal(OnlineIndex.Terms, File.ReadAllBytes(Path.Combine(card, "aether", "TERMS.TXT")));   // its terms too
        File.Delete(Idx(card));
        OnlineIndex.Write(card);
        Assert.Equal(Encoding.ASCII.GetString(py), File.ReadAllText(Idx(card), Encoding.ASCII));
        Assert.Equal(11, py.Count(x => x == (byte)'\n'));                                 // not SBKERIO4 nor SBTDD (Withdrawn)
        Assert.Contains("E5C67C32 10 2 1 AetherOnlineGames/SBBOMB/\tSATURN BOMBERMAN\n", Encoding.ASCII.GetString(py));   // its own title
        Assert.Contains(listed + " 2 2 1 AetherOnlineGames/SBDH/\tDIE HARD ARCADE 2P\n", Encoding.ASCII.GetString(py));   // the helper's key (no feed: no shown name)
        Assert.Contains("00000012 2 2 1 AetherOnlineGames/K4/\tKeriotosse!\n", Encoding.ASCII.GetString(py));
        Assert.Contains("C667E8AA 7 2 1 AetherOnlineGames/SBTANK/\tDEATH TANK\n", Encoding.ASCII.GetString(py));
        Assert.DoesNotContain("SBTDD", Encoding.ASCII.GetString(py));
        Assert.Contains("3FF25F23 4 2 1 AetherOnlineGames/SBWHX/\tWINTER HEAT 4P\n", Encoding.ASCII.GetString(py));
        Assert.Contains("EB1BE3FF 4 2 1 AetherOnlineGames/Nested/SBKERIO/\tKERIOTOSSE\n", Encoding.ASCII.GetString(py));
        Assert.DoesNotContain("SBKERIO4", Encoding.ASCII.GetString(py));
    }

    // 2026-12-21: Save dropped Saturn Bomberman and Battle Garegga from ONLINE.IDX: discs with our own boot files, whose image
    // is AETHER/SB.BIN, beside others with the older layout.
    [Fact]
    public void Discs_of_both_boot_layouts_and_every_payload_are_listed()
    {
        using var t = new TempCard();
        string card = NewCard(t), on = Path.Combine(card, "AetherOnlineGames");
        uint id = 0x30;
        var want = new List<string>();
        foreach (bool own in new[] { false, true })
            foreach (string magic in new[] { "FDP2", "FDP3", "FDP4", "FDP5" })
            {
                string name = (own ? "Own " : "Old ") + magic;
                string cue = OnlineDiscFixture.Make(Path.Combine(on, name), name, ++id, "GAME " + name.ToUpperInvariant(), magic: magic, own: own);
                Assert.Equal(OnlineKind.AetherOnline, OnlineBuckets.Detect(cue));
                want.Add($"{id:X8} 2 2 1 AetherOnlineGames/{name}/\tGAME {name.ToUpperInvariant()}\n");
            }
        Assert.Equal(want, OnlineIndex.Lines(card));
        Assert.Equal(8, OnlineIndex.Unlisted(card).Count);
        OnlineIndex.Write(card);
        Assert.Equal(string.Concat(want), File.ReadAllText(Idx(card)));
        Assert.Empty(OnlineIndex.Unlisted(card));
    }

    [Fact]
    public void Our_boot_files_without_a_payload_are_no_online_disc()
    {
        using var t = new TempCard();
        string cue = OnlineDiscFixture.Make(Path.Combine(t.Dir, "e"), "Empty", 0x24, "E", payload: false, own: true);
        Assert.Equal(OnlineKind.None, OnlineBuckets.Detect(cue));
        Assert.Null(OnlineIndex.ReadDisc(cue));
    }
}
