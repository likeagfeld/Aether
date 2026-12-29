// Aether Card Manager, GPL-3.0-or-later.
// The disc-set editor's model: USEREDIT.INI's [DISCSETS] section, its merge with the detected sets (DiscSets.Resolve/
// Apply), the organize plan and its undo (DiscSetOrganizer, CardEditSession.Apply), the interrupted-organize recovery,
// and that a saved override reaches LIBRARY.IDX's set bits and disc bytes (what the menu's lid swap reads). Every card
// here is a temp directory (TempCard), never an SD card.
using System.Text;
using VibeMenuCardManager.Core.Card;
using VibeMenuCardManager.Core.Disc;
using VibeMenuCardManager.Core.Formats;
using VibeMenuCardManager.Core.Saves;

namespace VibeMenuCardManager.Tests.Card;

public class DiscSetEditorTests
{
    // ---------- helpers ----------

    static byte[] Header(string product, string device, string title = "X") =>
        [.. SystemIdReader.Make(new Dictionary<string, string> { ["product"] = product, ["area"] = "J", ["title"] = title, ["device"] = device }), .. new byte[2048]];

    /// <summary>A disc as a .cue + .bin pair in `dir` (the .bin holds the System ID).</summary>
    static string Cue(string root, string dir, string stem, string product, string device)
    {
        string d = Path.Combine(root, dir.Replace('/', Path.DirectorySeparatorChar));
        Directory.CreateDirectory(d);
        File.WriteAllBytes(Path.Combine(d, stem + ".bin"), Header(product, device));
        File.WriteAllText(Path.Combine(d, stem + ".cue"), $"FILE \"{stem}.bin\" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n");
        return (dir == "" ? "" : dir + "/") + stem + ".cue";
    }

    static void Db(string root, params string[] keys)
    {
        Directory.CreateDirectory(Path.Combine(root, "aether"));
        File.WriteAllBytes(Path.Combine(root, "aether", "GAMES.DB"),
            GamesDb.Write([.. keys.Select(k => new GameRecord { Key = k, TitleEn = k, DiscCount = 3 })], [], new Dictionary<string, string>(), 20261127));
    }

    /// <summary>The Policenauts shape from the mockup: three discs and an alternate disc 1, each in its own folder at the
    /// root, plus an unrelated game. Returns the four set paths (disc 1, its alternate, disc 2, disc 3).</summary>
    internal static string[] Policenauts(string root)
    {
        Db(root, "T-70302G");
        var d1 = Cue(root, "Policenauts (Disc 1) (English v1.01)", "POLICENAUTS_1", "T-70302G", "CD-1/3");
        var alt = Cue(root, "Policenauts (Disc 1) (English v1.01) (AI Dub by Farkus)", "POLICENAUTS_1", "T-70302G", "CD-1/3");
        var d2 = Cue(root, "Policenauts (Disc 2) (English v1.01)", "POLICENAUTS_2", "T-70302G", "CD-2/3");
        var d3 = Cue(root, "Policenauts (Disc 3) (English v1.01)", "POLICENAUTS_3", "T-70302G", "CD-3/3");
        File.WriteAllBytes(Path.Combine(root, "Policenauts (Disc 1) (English v1.01)", "BOX.TGA"), [1, 2, 3]);
        Cue(root, "Other", "OTHER", "T-99999G", "CD-1/1");
        return [d1, alt, d2, d3];
    }

    static DiscSetEdit Set(string name, params (string Path, int Disc, bool Alt)[] m) =>
        new() { Name = name, Members = [.. m.Select(x => new DiscSetMember(x.Path, x.Disc, x.Alt))] };

    static List<(string, string, int, int)> Items(params (string Path, string Product, int Disc, int Total)[] x) => [.. x];

    static List<LibEntry> LibOf(string root) => LibraryIndex.Read(File.ReadAllBytes(Path.Combine(root, "aether", "LIBRARY.IDX"))).Entries;

    static RebuildResult Rebuild(string root, IReadOnlyList<DiscSetEdit>? sets) =>
        CardRebuilder.Run(root, 20261127, File.ReadAllBytes(Path.Combine(root, "aether", "GAMES.DB")), null, new Dictionary<string, string>(),
                          discSets: sets);

    /// <summary>Every file on the card but /aether (what an organize may touch), with its bytes' hash.</summary>
    static List<string> Games(TempCard c) => [.. c.Manifest().Where(r => !r.Path.StartsWith("aether", StringComparison.Ordinal)).Select(r => r.Path + " " + r.Sha256)];

    static List<string> Hashes(TempCard c) => [.. c.Manifest().Where(r => r.Sha256 != "").Select(r => r.Sha256).Order()];

    // ---------- USEREDIT.INI [DISCSETS] ----------

    [Fact]
    public void The_section_round_trips_sets_alternates_and_splits_and_other_readers_skip_it()
    {
        var sets = new List<DiscSetEdit>
        {
            Set("Policenauts (English v1.01)", ("a/1.cue", 1, false), ("b/1.cue", 1, true), ("c/2.cue", 2, false)),
            new() { Split = true, Members = [new DiscSetMember("x/y.cue", 0, false)] },
        };
        string text = UserEdits.Write(new Dictionary<string, UserEditRecord> { ["K"] = new() { Title = "T" } }) +
                      MatchOverrides.Write(new Dictionary<string, string> { ["a/1.cue"] = "K" }) + DiscSetOverrides.Write(sets);
        Assert.Contains("a/1.cue=1 Policenauts (English v1.01)\n", text);
        Assert.Contains("b/1.cue=1a Policenauts (English v1.01)\n", text);
        Assert.Contains("x/y.cue=0\n", text);
        var back = DiscSetOverrides.Parse(text);
        Assert.Equal(DiscSetOverrides.Write(sets), DiscSetOverrides.Write(back));
        Assert.Equal(["K"], UserEdits.Parse(text).Keys);                       // no phantom "DISCSETS" record
        Assert.Equal(new Dictionary<string, string> { ["a/1.cue"] = "K" }, MatchOverrides.Parse(text));
    }

    [Fact]
    public void A_bad_line_is_skipped_an_image_is_in_one_set_and_a_name_never_carries_an_equals_sign()
    {
        var back = DiscSetOverrides.Parse("[DISCSETS]\na.cue=1 A\na.cue=2 A\nb.cue=10 A\nc.cue=x A\nd.cue=2\ne=f.cue=2 A\n");
        var only = Assert.Single(back);
        Assert.Equal([new DiscSetMember("a.cue", 1, false), new DiscSetMember("e=f.cue", 2, false)], only.Members);
        Assert.Equal("Name  2", DiscSetOverrides.CleanName("Name = 2\n"));
    }

    // ---------- merge with the detected sets ----------

    [Fact]
    public void With_no_user_sets_the_build_is_the_detection_rule_bit_for_bit()
    {
        var items = Items(("A (Disc 1)/a.cue", "T-1", 1, 2), ("A (Disc 2)/a.cue", "T-1", 2, 2), ("A (Disc 1) [b]/a.cue", "T-1", 1, 2),
                          ("B/b_1.cue", "T-2", 1, 3), ("B/b_2.cue", "T-2", 2, 3), ("C.iso", "T-3", 1, 1));
        var want = DiscSets.Assign(items);
        var got = new int[items.Count];
        var sets = DiscSets.Resolve(items, []);
        for (int s = 0; s < sets.Count; s++)
            foreach (var (i, _, alt) in sets[s].Members) got[i] = (s + 1) << 4 | (alt ? DiscSets.FlagAlt : 0);
        Assert.Equal(want, got);
    }

    [Fact]
    public void A_user_set_tags_discs_the_header_does_not_and_keeps_set_ids_in_library_order()
    {
        // a translation whose headers both say 1/1 (no set detected), and a detected pair after it
        var items = Items(("Tr/Disc A.iso", "T-5", 1, 1), ("Tr/Disc B.iso", "T-5", 1, 1), ("Z (Disc 1)/z.cue", "T-6", 1, 2), ("Z (Disc 2)/z.cue", "T-6", 2, 2));
        var sets = DiscSets.Resolve(items, [Set("Tr", ("Tr/Disc B.iso", 2, false), ("Tr/Disc A.iso", 1, false))]);
        Assert.Equal(2, sets.Count);
        Assert.True(sets[0].User);
        Assert.Equal([(1, 2, false), (0, 1, false)], sets[0].Members);
        Assert.False(sets[1].User);
        Assert.Equal([2, 3], sets[1].Members.Select(m => m.Index));
    }

    [Fact]
    public void The_users_pick_launches_split_images_leave_their_set_and_a_number_with_only_alternates_still_launches()
    {
        var items = Items(("P1/p.cue", "T-7", 1, 2), ("P1 alt/p.cue", "T-7", 1, 2), ("P2/p.cue", "T-7", 2, 2));
        // the alternate (later in LIBRARY.IDX order) is the one the user wants to launch
        var s = Assert.Single(DiscSets.Resolve(items, [Set("P", ("P1 alt/p.cue", 1, false), ("P1/p.cue", 1, true), ("P2/p.cue", 2, true))]));
        Assert.Contains((1, 1, false), s.Members);
        Assert.Contains((0, 1, true), s.Members);
        Assert.Contains((2, 2, false), s.Members);                             // only an alternate of 2: it launches
        // "Split up": the detected set is gone, and one image alone is no set
        Assert.Empty(DiscSets.Resolve(items, [new DiscSetEdit { Split = true, Members = [new("P2/p.cue", 0, false)] }]));
        Assert.Empty(DiscSets.Resolve(items, [Set("P", ("P1/p.cue", 1, false), ("P2/p.cue", 1, false), ("P1 alt/p.cue", 1, true))]));
    }

    // ---------- the pipeline: a saved override gives the expected set bits ----------

    [Fact]
    public void A_saved_override_gives_the_set_bits_and_disc_bytes_the_lid_swap_reads()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        // detected: disc 1 primary (first in LIBRARY.IDX order), its AI Dub folder an alternate
        var det = LibraryIndex.Read(Rebuild(card.Dir, null).LibraryIdx).Entries.ToDictionary(e => e.Path);
        Assert.Equal(0x10, det[p[0]].Sets);
        Assert.Equal(0x14, det[p[1]].Sets);
        // the user picks the AI Dub to launch, and calls disc 3 disc 2 and disc 2 disc 3 (the header disagrees: the
        // user's number is what the menu swaps by)
        File.WriteAllText(Path.Combine(card.Dir, "aether", "USEREDIT.INI"), DiscSetOverrides.Write(
            [Set("Policenauts", (p[1], 1, false), (p[0], 1, true), (p[3], 2, false), (p[2], 3, false))]), Encoding.UTF8);
        var load = CardEditSession.Load(card.Dir, 20261127);
        var rb = Rebuild(card.Dir, load.DiscSets);
        var lib = LibraryIndex.Read(rb.LibraryIdx).Entries.ToDictionary(e => e.Path);
        Assert.Equal(1 << 4 | DiscSets.FlagAlt, lib[p[0]].Sets);
        Assert.Equal(1 << 4, lib[p[1]].Sets);
        Assert.Equal((2, 3), (lib[p[3]].Disc, lib[p[3]].DiscTotal));
        Assert.Equal((3, 3), (lib[p[2]].Disc, lib[p[2]].DiscTotal));
        Assert.Equal(0, lib["Other/OTHER.cue"].Sets);
        // the same through Prepare/Update (CardPipeline reads the card's USEREDIT.INI): CardBuilder with the parsed sets
        var gdb = File.ReadAllBytes(Path.Combine(card.Dir, "aether", "GAMES.DB"));
        var build = CardBuilder.Build(card.Dir, 20261127, new BuildOptions(gdb, new Dictionary<string, string>(), Compat: false,
            DiscSets: DiscSetOverrides.Parse(File.ReadAllText(Path.Combine(card.Dir, "aether", "USEREDIT.INI")))));
        Assert.Equal(lib.Values.OrderBy(e => e.Path, StringComparer.Ordinal).Select(e => (e.Path, e.Sets, e.Disc)),
                     LibraryIndex.Read(build.LibraryIdx).Entries.OrderBy(e => e.Path, StringComparer.Ordinal).Select(e => (e.Path, e.Sets, e.Disc)));
    }

    // ---------- the organize plan ----------

    [Fact]
    public void Organizing_moves_each_discs_own_folder_into_one_set_folder_and_names_the_alternate()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var set = Set("Policenauts (English v1.01)", (p[0], 1, false), (p[1], 1, true), (p[2], 2, false), (p[3], 3, false));
        var plan = DiscSetOrganizer.Plan(card.Dir, set);
        Assert.True(plan.Ok, string.Join("; ", plan.Errors));
        Assert.Equal("Policenauts (English v1.01)", plan.SetFolder);
        Assert.Equal(new MoveStep("mkdir", "", "Policenauts (English v1.01)"), plan.Steps[0]);
        Assert.Equal(4, plan.Moves);                                           // four folder renames, no file copied
        Assert.Equal("Policenauts (English v1.01)/Disc 1 (AI Dub by Farkus)/POLICENAUTS_1.cue", plan.Images[p[1]]);
        Assert.Equal("Policenauts (English v1.01)/Disc 3/POLICENAUTS_3.cue", plan.Images[p[3]]);

        var before = Hashes(card);
        DiscSetOrganizer.Execute(new CardFs(card.Dir), plan, [], null, CancellationToken.None);
        Assert.True(File.Exists(Path.Combine(card.Dir, "Policenauts (English v1.01)", "Disc 1", "BOX.TGA")));   // the cover went with its disc
        Assert.Equal(before, Hashes(card));                                    // every file still there, once: moved, not copied
        // and now it is organized: a second plan has nothing to do
        var again = DiscSetOrganizer.Plan(card.Dir, Set(set.Name, [.. set.Members.Select(m => (plan.Images[m.Path], m.Disc, m.Alt))]));
        Assert.True(again.Ok);
        Assert.Empty(again.Steps);
    }

    [Fact]
    public void Loose_discs_in_their_own_folder_move_with_the_files_their_cue_names_and_the_folder_takes_the_name()
    {
        using var card = new TempCard();
        Db(card.Dir);
        var a = Cue(card.Dir, "EZ", "Enemy Zero (Disc 0)", "T-1", "CD-1/2");
        var b = Cue(card.Dir, "EZ", "Enemy Zero (Disc 1)", "T-1", "CD-2/2");
        File.WriteAllBytes(Path.Combine(card.Dir, "EZ", "readme.txt"), [9]);
        var plan = DiscSetOrganizer.Plan(card.Dir, Set("Enemy Zero (USA)", (a, 1, false), (b, 2, false)));
        Assert.True(plan.Ok, string.Join("; ", plan.Errors));
        Assert.Equal(new MoveStep("move", "EZ", "Enemy Zero (USA)"), plan.Steps[0]);
        Assert.Contains(new MoveStep("move", "Enemy Zero (USA)/Enemy Zero (Disc 1).bin", "Enemy Zero (USA)/Disc 2/Enemy Zero (Disc 1).bin"), plan.Steps);
        DiscSetOrganizer.Execute(new CardFs(card.Dir), plan, [], null, CancellationToken.None);
        Assert.True(File.Exists(Path.Combine(card.Dir, "Enemy Zero (USA)", "Disc 1", "Enemy Zero (Disc 0).bin")));
        Assert.True(File.Exists(Path.Combine(card.Dir, "Enemy Zero (USA)", "readme.txt")));          // nothing else moves
        Assert.False(Directory.Exists(Path.Combine(card.Dir, "EZ")));
    }

    [Fact]
    public void A_plan_refuses_a_taken_name_a_hidden_name_a_too_long_path_and_two_moves_onto_one_place()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var set = Set("Other", (p[0], 1, false), (p[2], 2, false), (p[3], 3, false));
        Assert.Contains(DiscSetOrganizer.Plan(card.Dir, set).Errors, e => e.Contains("Other already exists", StringComparison.Ordinal));
        set.Name = "aether";
        Assert.Contains(DiscSetOrganizer.Plan(card.Dir, set).Errors, e => e.Contains("hides", StringComparison.Ordinal));
        set.Name = new string('x', 240);
        Assert.Contains(DiscSetOrganizer.Plan(card.Dir, set).Errors, e => e.Contains("255 bytes", StringComparison.Ordinal));
        set.Name = "Policenauts";
        var taken = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "policenauts" };
        Assert.Contains(DiscSetOrganizer.Plan(card.Dir, set, taken).Errors, e => e.Contains("two moves", StringComparison.Ordinal));
        set.Members.Add(new DiscSetMember("gone/x.cue", 4, false));
        Assert.Contains(DiscSetOrganizer.Plan(card.Dir, set).Errors, e => e.Contains("not on the card", StringComparison.Ordinal));
    }

    [Fact]
    public void A_shared_container_is_never_renamed_after_the_game()
    {
        using var card = new TempCard();
        Db(card.Dir);
        var a = Cue(card.Dir, "Games/X (Disc 1)", "x1", "T-1", "CD-1/2");
        var b = Cue(card.Dir, "Games/X (Disc 2)", "x2", "T-1", "CD-2/2");
        var plan = DiscSetOrganizer.Plan(card.Dir, Set("X", (a, 1, false), (b, 2, false)));
        Assert.Equal("Games/X", plan.SetFolder);
        Assert.DoesNotContain(plan.Steps, s => s.From == "Games");
    }

    // ---------- Save changes: the move, its undo, and the recovery ----------

    internal static CardLoad StageOrganize(string root, string[] p, bool fav = true)
    {
        var load = CardEditSession.Load(root, 20261127);
        load.DiscSets.Add(Set("Policenauts (English v1.01)", (p[0], 1, false), (p[1], 1, true), (p[2], 2, false), (p[3], 3, false)));
        load.DiscSets[0].Organize = true;
        if (fav) load.Rows.First(r => r.Path == p[2]).Favorite = true;
        return load;
    }

    [Fact]
    public void Save_changes_organizes_the_set_and_its_favorite_override_and_set_bits_follow_the_moved_images()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        File.WriteAllText(Path.Combine(card.Dir, "aether", "RECENT.TXT"), p[2] + "\nOther/OTHER.cue\n");
        var load = StageOrganize(card.Dir, p);
        var r2 = load.Rows.First(r => r.Path == p[2]);
        r2.TitleOverride = "My Disc 2";
        r2.MatchOverride = "T-70302G";
        Assert.True(CardEditSession.HasChanges(load));
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("MOVED on the card, not copied", StringComparison.Ordinal));
        var report = CardEditSession.Apply(new CardFs(card.Dir), load, 20261127, null, CancellationToken.None);
        Assert.Contains(report.Steps, s => s.StartsWith("ORGANIZED", StringComparison.Ordinal));
        Assert.False(File.Exists(Path.Combine(card.Dir, "aether", "DISCSET.JNL")));

        string d2 = "Policenauts (English v1.01)/Disc 2/POLICENAUTS_2.cue";
        var again = CardEditSession.Load(card.Dir, 20261127);
        Assert.Null(again.PendingRecovery);
        Assert.Contains(d2, again.DiscSets.Single().Members.Select(m => m.Path));
        Assert.True(again.Rows.Single(r => r.Path == d2).Favorite);
        Assert.Equal("My Disc 2", again.Rows.Single(r => r.Path == d2).TitleOverride);
        Assert.Equal("T-70302G", again.Rows.Single(r => r.Path == d2).MatchOverride);
        // the set's folder row takes its first disc's cover; the disc keeps its own
        Assert.Equal([1, 2, 3], File.ReadAllBytes(Path.Combine(card.Dir, "Policenauts (English v1.01)", "FOLDER.TGA")));
        Assert.True(File.Exists(Path.Combine(card.Dir, "Policenauts (English v1.01)", "Disc 1", "BOX.TGA")));
        Assert.Equal([d2, "Other/OTHER.cue"], again.RecentPaths);
        Assert.False(CardEditSession.HasChanges(again));
        var lib = LibOf(card.Dir).ToDictionary(e => e.Path);
        Assert.Equal(1 << 4, lib["Policenauts (English v1.01)/Disc 1/POLICENAUTS_1.cue"].Sets);
        Assert.Equal(1 << 4 | DiscSets.FlagAlt, lib["Policenauts (English v1.01)/Disc 1 (AI Dub by Farkus)/POLICENAUTS_1.cue"].Sets);
        Assert.Equal(1 << 4, lib[d2].Sets);
    }

    [Fact]
    public void A_failure_part_way_moves_everything_back_and_leaves_no_journal()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var before = card.Manifest();
        var load = StageOrganize(card.Dir, p);
        int n = 0;
        var fs = new CardFs(card.Dir) { BeforeRename = to => { if (to.Contains("Disc 2", StringComparison.Ordinal) && ++n == 1) throw new IOException("card pulled"); } };
        var e = Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(fs, load, 20261127, null, CancellationToken.None));
        Assert.Contains("card pulled", e.Message);
        Assert.Equal(before, card.Manifest());
    }

    [Fact]
    public void An_organize_cut_off_part_way_is_put_back_by_the_next_save()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var gamesBefore = Games(card);
        File.WriteAllText(Path.Combine(card.Dir, "aether", "FAVS.TXT"), p[0] + "\n");
        var plan = CardEditSession.OrganizePlans(card.Dir, StageOrganize(card.Dir, p, fav: false)).Single();
        // the power goes after the journal and two of the moves
        File.WriteAllText(Path.Combine(card.Dir, "aether", "DISCSET.JNL"), DiscSetOrganizer.JournalText([plan]), Encoding.UTF8);
        var cut = new MovePlan { Steps = [.. plan.Steps.Take(3)] };
        DiscSetOrganizer.Execute(new CardFs(card.Dir), cut, [], null, CancellationToken.None);
        Assert.NotEqual(gamesBefore, Games(card));

        var load = CardEditSession.Load(card.Dir, 20261127);
        Assert.NotNull(load.PendingRecovery);
        Assert.True(load.Rows.Single(r => r.Path == plan.Images[p[0]]).Favorite);   // found by the path it goes back to
        // an organize staged on top of a journal it did not read is refused, the journal never replaced
        var stale = StageOrganize(card.Dir, p, fav: false);
        stale.PendingRecovery = null;
        Assert.Throws<ApplyStoppedException>(() => CardEditSession.Apply(new CardFs(card.Dir), stale, 20261127, null, CancellationToken.None));
        Assert.Contains(PreSaveChecks.Run(card.Dir, stale, null, long.MaxValue), s => s.Contains("not finished", StringComparison.Ordinal));
        Assert.True(CardEditSession.HasChanges(load));
        Assert.Contains(CardEditSession.Describe(load), d => d.Contains("cut off", StringComparison.Ordinal));
        load.DiscSets.Add(new DiscSetEdit { Name = "X", Organize = true, Members = [new(p[0], 1, false), new(p[2], 2, false)] });
        Assert.Contains(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue), s => s.Contains("cut off", StringComparison.Ordinal));
        load.DiscSets.Clear();
        CardEditSession.Apply(new CardFs(card.Dir), load, 20261127, null, CancellationToken.None);
        Assert.Equal(gamesBefore, Games(card));
        Assert.False(File.Exists(Path.Combine(card.Dir, "aether", "DISCSET.JNL")));
        Assert.Contains(p[2], LibOf(card.Dir).Select(e => e.Path));
        Assert.Equal(p[0] + "\n", File.ReadAllText(Path.Combine(card.Dir, "aether", "FAVS.TXT")).Replace("\r", ""));
    }

    [Fact]
    public void Pre_save_checks_block_a_locked_image_a_plan_error_and_a_full_card()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var load = StageOrganize(card.Dir, p, fav: false);
        Assert.Empty(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue));
        using (File.Open(Path.Combine(card.Dir, "Policenauts (Disc 2) (English v1.01)", "POLICENAUTS_2.bin"), FileMode.Open, FileAccess.Read, FileShare.Read))
            Assert.Contains(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue), s => s.Contains("open in another program", StringComparison.Ordinal));
        string ro = Path.Combine(card.Dir, "Policenauts (Disc 3) (English v1.01)", "POLICENAUTS_3.bin");
        File.SetAttributes(ro, FileAttributes.ReadOnly);                      // a read-only file still moves
        try { Assert.Empty(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue)); }
        finally { File.SetAttributes(ro, FileAttributes.Normal); }
        Assert.Contains(PreSaveChecks.Run(card.Dir, load, null, 100), s => s.Contains("not enough free space", StringComparison.Ordinal));
        Directory.CreateDirectory(Path.Combine(card.Dir, "Policenauts (English v1.01)", "junk"));
        File.WriteAllBytes(Path.Combine(card.Dir, "Policenauts (English v1.01)", "junk", "other.iso"), Header("T-2", "CD-1/1"));
        Assert.Contains(PreSaveChecks.Run(card.Dir, load, null, long.MaxValue), s => s.Contains("already exists", StringComparison.Ordinal));
    }

    [Fact]
    public void Undo_reverts_a_disc_set_edit_and_its_staged_organize()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var load = CardEditSession.Load(card.Dir, 20261127);
        var h = new EditHistory();
        h.Push(load);
        load.DiscSets.Add(Set("P", (p[0], 1, false), (p[2], 2, false)));
        load.DiscSets[0].Organize = true;
        Assert.True(CardEditSession.HasChanges(load));
        h.Undo(load);
        Assert.Empty(load.DiscSets);
        Assert.False(CardEditSession.HasChanges(load));
    }

    [Fact]
    public void The_list_status_is_OK_or_the_first_reason_to_review()
    {
        using var card = new TempCard();
        var p = Policenauts(card.Dir);
        var load = CardEditSession.Load(card.Dir, 20261127);
        var set = Assert.Single(DiscSetViews.All(load));
        Assert.Equal("Review: 2 versions of disc 1", set.ListStatus);
        Assert.Equal(["2 versions of disc 1", "not organized"], DiscSetViews.ReviewReasons(set));

        load.DiscSets.Add(Set("P", (p[0], 1, false), (p[1], 1, true), (p[2], 2, false), (p[3], 3, false)));
        set = Assert.Single(DiscSetViews.All(load));
        Assert.False(set.NeedsReview);
        Assert.Equal("OK", set.ListStatus);
        Assert.Empty(DiscSetViews.ReviewReasons(set));

        load.DiscSets[0] = Set("P", (p[0], 1, false), (p[3], 3, false));
        Assert.Equal("Review: no disc 2", DiscSetViews.All(load).Single(v => v.Edit != null).ListStatus);
        load.DiscSets[0] = Set("P", (p[0], 1, false), (p[3], 2, false));
        Assert.Equal("Review: disc 2's header says disc 3", DiscSetViews.All(load).Single(v => v.Edit != null).ListStatus);
    }
}
