// Aether Card Manager, GPL-3.0-or-later.
// The menu music's cache: once per PC under the app-data folder, by the file's hash; a copy found elsewhere is taken
// only when it is the pinned file; a cached file that changed is not trusted.
using VibeMenuCardManager.Core.Backup;
using VibeMenuCardManager.Core.Music;

namespace VibeMenuCardManager.Tests.Music;

public class MusicCacheTests
{
    [Fact]
    public void The_cache_is_in_the_app_data_folder_the_app_already_uses()
    {
        Assert.Equal(Path.Combine(AppDataDir.Get(), "music"), MusicCache.Default.Root);
        var f = new MusicFile("BGM.MUS", 5, new string('a', 64));
        Assert.Equal(Path.Combine(AppDataDir.Get(), "music", new string('a', 64), "BGM.MUS"), MusicCache.Default.PathOf(f));
    }

    [Fact]
    public void A_checked_file_is_found_and_one_that_changed_since_is_thrown_out()
    {
        using var m = new Made();
        Assert.Null(m.Cache.Find(m.File));
        string p = m.Cached();
        Assert.Equal(p, m.Cache.Find(m.File));
        byte[] spoiled = (byte[])m.Body.Clone();
        spoiled[1234] ^= 0xFF;
        File.WriteAllBytes(p, spoiled);                                  // the same size, one byte changed
        File.SetLastWriteTimeUtc(p, DateTime.UtcNow.AddMinutes(5));
        Assert.Null(m.Cache.Find(m.File));
        Assert.False(File.Exists(p));
    }

    [Fact]
    public async Task A_copy_from_elsewhere_is_taken_only_when_it_is_the_pinned_file()
    {
        using var m = new Made();
        string right = Path.Combine(m.Tmp.Dir, "old", "release", "BGM.MUS"), wrong = Path.Combine(m.Tmp.Dir, "wrong.MUS"), small = Path.Combine(m.Tmp.Dir, "small.MUS");
        Directory.CreateDirectory(Path.GetDirectoryName(right)!);
        File.WriteAllBytes(right, m.Body);
        File.WriteAllBytes(wrong, TempCard.DataBytes(99, m.Body.Length));
        File.WriteAllBytes(small, m.Body[..1000]);
        Assert.False(await m.Cache.AdoptAsync(m.File, Path.Combine(m.Tmp.Dir, "none.MUS")));
        Assert.False(await m.Cache.AdoptAsync(m.File, small));
        Assert.False(await m.Cache.AdoptAsync(m.File, wrong));
        Assert.Null(m.Cache.Find(m.File));
        Assert.Empty(Directory.Exists(Path.Combine(m.Cache.Root, m.File.Sha256)) ? Directory.GetFiles(Path.Combine(m.Cache.Root, m.File.Sha256)) : []);
        Assert.True(await m.Cache.AdoptAsync(m.File, right));
        Assert.Equal(m.Body, File.ReadAllBytes(m.Cache.Find(m.File)!));
        Assert.Equal(m.Body, File.ReadAllBytes(right));                  // a copy: the other place keeps its file
    }

    [Fact]
    public void The_players_answer_and_the_checked_card_copies_are_remembered()
    {
        using var m = new Made();
        Assert.Null(m.Cache.Wanted);
        m.Cache.Wanted = false;
        Assert.False(new MusicCache(m.Cache.Root).Wanted);
        m.Cache.Wanted = true;
        Assert.True(new MusicCache(m.Cache.Root).Wanted);
        m.Cache.Wanted = null;
        Assert.Null(new MusicCache(m.Cache.Root).Wanted);

        string card = MusicCard.FileOn(m.Card());
        Directory.CreateDirectory(Path.GetDirectoryName(card)!);
        File.WriteAllBytes(card, m.Body);
        Assert.False(m.Cache.KnownOnCard(card, m.File));
        m.Cache.RememberCard(card, m.File);
        Assert.True(new MusicCache(m.Cache.Root).KnownOnCard(card, m.File));
        File.SetLastWriteTimeUtc(card, DateTime.UtcNow.AddMinutes(7));   // written again since: not known any more
        Assert.False(m.Cache.KnownOnCard(card, m.File));
        Assert.True(m.Cache.Wanted is null);                             // the two do not disturb each other
    }
}
