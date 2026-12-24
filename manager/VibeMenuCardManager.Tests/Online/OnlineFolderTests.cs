// Aether Card Manager, GPL-3.0-or-later.
// "Make a disc for another drive or for burning" (Aether Online Lite): the same patch and checks as a card's disc
// (PrepareAsync), written to a PC folder as <out>/<name>/<name>.cue + "<name> (Track NN).bin", or as one .bin with a
// matching cue; nothing card-only (no AetherOnlineGames, no ONLINE.IDX). Synthetic data only (LiteFixture).
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class OnlineFolderTests
{
    const string Name = LiteImage.Name;
    static string T(int n) => $"{Name} (Track {n:00}).bin";

    static OnlineSourceFound Found(LiteImage s) => Assert.Single(OnlinePatcher.Find(s.List, Path.GetDirectoryName(s.Dir)!));

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task The_users_image_becomes_a_plain_disc_folder_named_for_the_game(bool merged)
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), merged);
        string outDir = Path.Combine(t.Dir, "out");
        var http = s.Serve();
        var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(http), Found(s), outDir);
        string dir = Path.Combine(outDir, Name);
        Assert.Equal(dir, made.Folder);
        Assert.Equal(Path.Combine(dir, Name + ".cue"), made.Cue);
        Assert.Equal([T(1), T(2), T(3), Name + ".cue"], Directory.GetFiles(dir).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
        Assert.Equal([Name], Directory.GetFileSystemEntries(outDir).Select(Path.GetFileName));          // nothing else, no hidden folder left
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(Path.Combine(dir, T(1)))));
        Assert.Equal(s.Audio2, File.ReadAllBytes(Path.Combine(dir, T(2))));
        Assert.Equal(s.Audio3, File.ReadAllBytes(Path.Combine(dir, T(3))));
        Assert.Equal($"FILE \"{T(1)}\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     $"FILE \"{T(2)}\" BINARY\r\n  TRACK 02 AUDIO\r\n    INDEX 00 00:00:00\r\n    INDEX 01 00:02:00\r\n" +
                     $"FILE \"{T(3)}\" BINARY\r\n  TRACK 03 AUDIO\r\n    INDEX 01 00:00:00\r\n",
                     File.ReadAllText(made.Cue));
        Assert.Equal([T(1), T(2), T(3), Name + ".cue"], made.Files.Order(StringComparer.Ordinal).ToList());
        Assert.Equal([s.PatchUrl], http.Asked);
        Assert.Equal(s.Source, File.ReadAllBytes(Directory.GetFiles(s.Dir, "*.bin").Order().First())[..s.Source.Length]);   // the image only read
    }

    [Fact]
    public async Task An_image_that_is_not_the_retail_disc_writes_nothing()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var found = Found(s);
        string t1 = Path.Combine(s.Dir, "Saturn Bomberman (USA) (1S) (Track 01).bin");
        var b = File.ReadAllBytes(t1);
        b[100] ^= 1;
        File.WriteAllBytes(t1, b);
        string outDir = Path.Combine(t.Dir, "out");
        await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), found, outDir));
        Assert.False(Directory.Exists(outDir) && Directory.EnumerateFileSystemEntries(outDir).Any());
    }

    [Fact]
    public async Task A_patched_track_that_is_not_the_feeds_target_md5_writes_nothing()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var found = Found(s);
        found = found with { Game = found.Game with { TargetMd5 = new string('0', 32) } };
        string outDir = Path.Combine(t.Dir, "out");
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), found, outDir));
        Assert.Contains("nothing was written", e.Message);
        Assert.False(Directory.Exists(outDir) && Directory.EnumerateFileSystemEntries(outDir).Any());
    }

    [Fact]
    public async Task A_folder_of_the_name_already_there_is_kept_and_the_disc_goes_beside_it_as_name_2()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string outDir = Path.Combine(t.Dir, "out"), mine = Path.Combine(outDir, Name);
        Directory.CreateDirectory(mine);
        File.WriteAllText(Path.Combine(mine, "notes.txt"), "mine");
        var made = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), outDir);
        Assert.Equal(Path.Combine(outDir, Name + " (2)"), made.Folder);
        Assert.True(File.Exists(Path.Combine(made.Folder, Name + " (2) (Track 01).bin")));
        Assert.Equal(["notes.txt"], Directory.GetFiles(mine).Select(f => Path.GetFileName(f)));
        Assert.Equal("mine", File.ReadAllText(Path.Combine(mine, "notes.txt")));
    }

    [Fact]
    public async Task A_folder_that_appears_before_the_write_is_refused_and_left_as_it_was()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        string outDir = Path.Combine(t.Dir, "out");
        var d = await OnlinePatcher.PrepareAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "work"), default, null,
                                                 OnlinePatcher.FolderNames(outDir));
        string there = Path.Combine(outDir, Name);
        Directory.CreateDirectory(there);
        File.WriteAllText(Path.Combine(there, "x.txt"), "x");
        Assert.Contains("could not be made", Assert.Throws<OnlinePatchException>(() => OnlinePatcher.WriteFolder(d, outDir, singleBin: false)).Message);
        Assert.Equal(["x.txt"], Directory.GetFiles(there).Select(f => Path.GetFileName(f)));
        Assert.Equal([Name], Directory.GetFileSystemEntries(outDir).Select(Path.GetFileName));
    }

    // Some drives (some Fenrir setups) want one file: the single-.bin disc is every track of the multi-file one, back to
    // back, and its cue puts each INDEX at the track's start in the .bin (the patched Track 01's size, not the retail
    // one's) plus where the multi-file cue has it.
    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public async Task The_single_bin_disc_is_the_multi_file_disc_in_one_file_with_its_indexes_moved_by_each_tracks_start(bool merged)
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"), merged);
        var multi = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "multi"));
        var one = await OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "one"), singleBin: true);
        Assert.Equal(Path.Combine(t.Dir, "one", Name), one.Folder);
        Assert.Equal([Name + ".bin", Name + ".cue"], Directory.GetFiles(one.Folder).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
        byte[] bin = File.ReadAllBytes(Path.Combine(one.Folder, Name + ".bin"));
        Assert.Equal([.. s.Target, .. s.Audio2, .. s.Audio3], bin);
        long t1 = s.Target.Length / 2352, t2 = t1 + s.Audio2.Length / 2352;                   // 45 and 205 frames
        Assert.Equal($"FILE \"{Name}.bin\" BINARY\r\n  TRACK 01 MODE1/2352\r\n    INDEX 01 00:00:00\r\n" +
                     $"  TRACK 02 AUDIO\r\n    INDEX 00 00:00:45\r\n    INDEX 01 00:02:45\r\n" +
                     $"  TRACK 03 AUDIO\r\n    INDEX 01 00:02:55\r\n", File.ReadAllText(one.Cue));
        Assert.Equal((45, 205), (t1, t2));
        // read back as any drive would: the same tracks, the same bytes, the same indexes as the multi-file disc
        var a = SourceImage.Open(multi.Cue)!;
        var b = SourceImage.Open(one.Cue)!;
        Assert.Equal(a.Tracks.Select(x => (x.No, x.Mode, x.Length)), b.Tracks.Select(x => (x.No, x.Mode, x.Length)));
        Assert.Equal(a.Tracks.Select(x => string.Join(",", x.Indices)), b.Tracks.Select(x => string.Join(",", x.Indices)));
        foreach (var (x, y) in a.Tracks.Zip(b.Tracks))
            Assert.Equal(File.ReadAllBytes(x.File).AsSpan((int)x.Offset, (int)x.Length).ToArray(), bin.AsSpan((int)y.Offset, (int)y.Length).ToArray());
    }

    [Fact]
    public async Task A_single_bin_of_a_disc_with_a_wave_track_is_refused()
    {
        using var t = new TempCard();
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        File.WriteAllText(s.Cue, File.ReadAllText(s.Cue).Replace("(Track 03).bin\" BINARY", "(Track 03).bin\" WAVE"));
        string outDir = Path.Combine(t.Dir, "out");
        var e = await Assert.ThrowsAsync<OnlinePatchException>(() => OnlinePatcher.MakeToFolderAsync(new HttpClient(s.Serve()), Found(s), outDir, singleBin: true));
        Assert.Contains("one .bin", e.Message);
        Assert.False(Directory.Exists(outDir) && Directory.EnumerateFileSystemEntries(outDir).Any());
    }

    // ----- Aether Online Lite's save: made and checked in a work folder, then copied to the folder the user picks (any
    // writable path, a network share too), every copied file checked (size and md5), nothing half-written left -----

    static async Task<(LiteImage S, OnlineFolderDisc Made)> Prepared(TempCard t, bool singleBin = false)
    {
        var s = LiteImage.Make(Path.Combine(t.Dir, "images"));
        var made = await OnlinePatcher.PrepareFolderAsync(new HttpClient(s.Serve()), Found(s), Path.Combine(t.Dir, "work"), singleBin);
        return (s, made);
    }

    [Fact]
    public async Task A_made_disc_is_copied_to_the_chosen_folder_with_every_file_checked()
    {
        using var t = new TempCard();
        var (s, made) = await Prepared(t);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(Path.Combine(made.Folder, T(1)))));   // checked before any copy
        string target = Path.Combine(t.Dir, "share", "Saturn");
        Assert.False(OnlinePatcher.HasDisc(target, made));
        var saved = OnlinePatcher.CopyDisc(made, target);
        Assert.Equal(Path.Combine(target, Name), saved.Folder);
        Assert.Equal(Path.Combine(target, Name, Name + ".cue"), saved.Cue);
        foreach (var f in made.Files) Assert.Equal(File.ReadAllBytes(Path.Combine(made.Folder, f)), File.ReadAllBytes(Path.Combine(saved.Folder, f)));
        Assert.Equal([Name], Directory.GetFileSystemEntries(target).Select(Path.GetFileName));             // no hidden folder left
        Assert.True(OnlinePatcher.HasDisc(target, made));
    }

    [Fact]
    public async Task A_copy_that_fails_midway_leaves_nothing_in_the_chosen_folder()
    {
        using var t = new TempCard();
        var (_, made) = await Prepared(t);
        string target = Path.Combine(t.Dir, "share");
        int n = 0;
        void Dropping(string from, string to)
        {
            if (++n == 2) { File.WriteAllBytes(to, [1, 2, 3]); throw new IOException("The network name is no longer available."); }
            File.Copy(from, to);
        }
        var e = Assert.Throws<OnlinePatchException>(() => OnlinePatcher.CopyDisc(made, target, copyFile: Dropping));
        Assert.Contains("The network name is no longer available", e.Message);
        Assert.Contains("nothing was left there", e.Message);
        Assert.False(Directory.Exists(target) && Directory.EnumerateFileSystemEntries(target).Any());
    }

    [Fact]
    public async Task A_copied_file_that_does_not_match_is_refused_and_nothing_is_left()
    {
        using var t = new TempCard();
        var (_, made) = await Prepared(t);
        string target = Path.Combine(t.Dir, "share");
        void Flipping(string from, string to)
        {
            var b = File.ReadAllBytes(from);
            if (from.EndsWith("(Track 02).bin", StringComparison.Ordinal)) b[^1] ^= 1;      // same size, another md5
            File.WriteAllBytes(to, b);
        }
        var e = Assert.Throws<OnlinePatchException>(() => OnlinePatcher.CopyDisc(made, target, copyFile: Flipping));
        Assert.Contains("did not copy correctly", e.Message);
        Assert.False(Directory.Exists(target) && Directory.EnumerateFileSystemEntries(target).Any());
    }

    [Fact]
    public async Task A_folder_that_has_the_disc_is_refused_unless_replaced_and_a_failed_replace_keeps_the_old_disc()
    {
        using var t = new TempCard();
        var (s, made) = await Prepared(t);
        string target = Path.Combine(t.Dir, "share"), old = Path.Combine(target, Name);
        Directory.CreateDirectory(old);
        File.WriteAllText(Path.Combine(old, Name + ".cue"), "old");
        Assert.True(OnlinePatcher.HasDisc(target, made));
        Assert.Contains("already has", Assert.Throws<OnlinePatchException>(() => OnlinePatcher.CopyDisc(made, target)).Message);
        Assert.Equal("old", File.ReadAllText(Path.Combine(old, Name + ".cue")));
        // a replace whose copy fails: the old disc is still there, nothing else
        Assert.Throws<OnlinePatchException>(() => OnlinePatcher.CopyDisc(made, target, replace: true, copyFile: (_, _) => throw new IOException("gone")));
        Assert.Equal("old", File.ReadAllText(Path.Combine(old, Name + ".cue")));
        Assert.Equal([Name], Directory.GetFileSystemEntries(target).Select(Path.GetFileName));
        // a replace that works: the new disc, the old one gone, no hidden folder left
        var saved = OnlinePatcher.CopyDisc(made, target, replace: true);
        Assert.Equal(s.Game.TargetMd5, LiteImage.Md5(File.ReadAllBytes(Path.Combine(saved.Folder, T(1)))));
        Assert.Equal([T(1), T(2), T(3), Name + ".cue"], Directory.GetFiles(saved.Folder).Select(f => Path.GetFileName(f)).Order(StringComparer.Ordinal).ToList());
        Assert.Equal([Name], Directory.GetFileSystemEntries(target).Select(Path.GetFileName));
    }

    [Theory]
    [InlineData(@"\\server\share\Saturn discs", true)]
    [InlineData(@"\\192.168.1.20\burn", true)]
    [InlineData(@"D:\Burn", true)]
    [InlineData(@"Burn", false)]
    [InlineData(@"", false)]
    [InlineData(@"\\server", false)]
    public void A_network_share_is_a_place_to_save_and_a_relative_path_is_not(string folder, bool ok) =>
        Assert.Equal(ok, OnlinePatcher.SaveFolderProblem(folder) == null);

    // A real network path to this PC's own drive (its admin share), when it can be reached.
    [SkippableFact]
    public async Task A_disc_is_saved_to_a_network_path()
    {
        using var t = new TempCard();
        string unc = @"\\localhost\" + t.Dir[0] + "$" + t.Dir[2..];
        Skip.IfNot(OperatingSystem.IsWindows() && Directory.Exists(unc), "this PC's admin share is not reachable");
        var (s, made) = await Prepared(t, singleBin: true);
        var saved = OnlinePatcher.CopyDisc(made, Path.Combine(unc, "share"));
        Assert.StartsWith(@"\\localhost\", saved.Folder);
        Assert.Equal([.. s.Target, .. s.Audio2, .. s.Audio3], File.ReadAllBytes(Path.Combine(t.Dir, "share", Name, Name + ".bin")));
    }
}
