// Aether Card Manager, GPL-3.0-or-later.
using VibeMenuCardManager.Core.About;
using VibeMenuCardManager.Core.Update;

namespace VibeMenuCardManager.Tests.About;

public class CrashLogTests
{
    static readonly BuildInfo Build = new("0.3", "20261223.1500", "abc1234", true, 7);
    static readonly DateTime At = new(2026, 12, 24, 3, 4, 5, DateTimeKind.Utc);

    sealed class TempDir : IDisposable
    {
        public string Dir { get; } = Path.Combine(Path.GetTempPath(), "aether-crashlog-" + Guid.NewGuid().ToString("N")[..8]);
        public TempDir() => Directory.CreateDirectory(Dir);
        public void Dispose() { try { Directory.Delete(Dir, true); } catch (IOException) { } }
    }

    static Exception Thrown(string message)
    {
        try { throw new InvalidOperationException(message, new IOException("inner one")); }
        catch (Exception e) { return e; }
    }

    [Fact]
    public void A_crash_is_written_with_its_time_build_system_and_stack()
    {
        using var t = new TempDir();
        string? path = CrashLog.Write(t.Dir, Thrown("it broke"), CrashLog.Kind.Crash, Build, At, home: null);
        Assert.Equal(Path.Combine(t.Dir, "crash-20261224-030405.log"), path);
        string text = File.ReadAllText(path!);
        Assert.Contains("2026-12-24 03:04:05 UTC", text);
        Assert.Contains("0.3 beta 7", text);
        Assert.Contains("Build 2026-12-23 15:00 UTC", text);
        Assert.Contains("abc1234", text);
        Assert.Contains(System.Runtime.InteropServices.RuntimeInformation.OSDescription, text);
        Assert.Contains("InvalidOperationException: it broke", text);
        Assert.Contains("IOException: inner one", text);
        Assert.Contains(nameof(Thrown), text);                      // the stack
        Assert.DoesNotContain("\r", text);
    }

    [Fact]
    public void The_home_folder_is_shortened_everywhere_in_the_text()
    {
        string home = OperatingSystem.IsWindows() ? @"C:\Users\somebody" : "/home/somebody";
        string other = OperatingSystem.IsWindows() ? @"D:\Users\builder\src\App.cs" : "/Users/builder/src/App.cs";
        string said = CrashLog.Shorten($"could not open {home}{Path.DirectorySeparatorChar}AppData{Path.DirectorySeparatorChar}x.ini at {other}:12", home);
        Assert.DoesNotContain("somebody", said);
        Assert.DoesNotContain("builder", said);
        Assert.Contains("~" + Path.DirectorySeparatorChar + "AppData", said);
        Assert.Contains("src", said);

        using var t = new TempDir();
        string text = File.ReadAllText(CrashLog.Write(t.Dir, Thrown("no " + home + " here"), CrashLog.Kind.Crash, Build, At, home)!);
        Assert.DoesNotContain("somebody", text);
    }

    [Fact]
    public void Only_the_newest_few_are_kept_and_a_long_one_is_cut()
    {
        using var t = new TempDir();
        for (int i = 0; i < CrashLog.Keep + 3; i++)
            CrashLog.Write(t.Dir, Thrown("n" + i), CrashLog.Kind.Crash, Build, At.AddSeconds(i), null);
        var left = Directory.GetFiles(t.Dir, "crash-*.log").Select(Path.GetFileName).Order().ToList();
        Assert.Equal(CrashLog.Keep, left.Count);
        Assert.Equal("crash-20261224-030408.log", left[0]);       // the three oldest went

        string big = CrashLog.Write(t.Dir, Thrown(new string('x', CrashLog.MaxChars * 2)), CrashLog.Kind.Crash, Build, At.AddMinutes(1), null)!;
        Assert.True(new FileInfo(big).Length <= CrashLog.MaxChars + 64);
    }

    [Fact]
    public void Two_in_the_same_second_do_not_write_over_each_other_and_the_same_exception_is_written_once()
    {
        using var t = new TempDir();
        var x = Thrown("one");
        string a = CrashLog.Write(t.Dir, x, CrashLog.Kind.Crash, Build, At, null)!;
        string b = CrashLog.Write(t.Dir, Thrown("two"), CrashLog.Kind.Crash, Build, At, null)!;
        Assert.NotEqual(a, b);
        Assert.Contains("one", File.ReadAllText(a));
        Assert.Null(CrashLog.Write(t.Dir, x, CrashLog.Kind.Crash, Build, At.AddSeconds(5), null));   // the handler after the catch
        Assert.Equal(2, Directory.GetFiles(t.Dir, "crash-*.log").Length);
    }

    [Fact]
    public void Writing_never_throws()
    {
        using var t = new TempDir();
        string file = Path.Combine(t.Dir, "a-file");
        File.WriteAllText(file, "");
        Assert.Null(CrashLog.Write(Path.Combine(file, "under-a-file"), Thrown("x"), CrashLog.Kind.Crash, Build, At, null));
    }

    [Fact]
    public void The_next_start_says_where_the_log_is_once()
    {
        using var t = new TempDir();
        Assert.Null(CrashLog.TakeNotice(t.Dir));
        string path = CrashLog.Write(t.Dir, Thrown("x"), CrashLog.Kind.Crash, Build, At, null)!;
        Assert.Equal(CrashLog.Notice(path), CrashLog.TakeNotice(t.Dir));
        Assert.Contains(path, CrashLog.Notice(path));
        Assert.Null(CrashLog.TakeNotice(t.Dir));                    // said once
        string later = CrashLog.Write(t.Dir, Thrown("y"), CrashLog.Kind.Crash, Build, At.AddHours(1), null)!;
        Assert.Equal(CrashLog.Notice(later), CrashLog.TakeNotice(t.Dir));
    }

    [Fact]
    public void A_background_task_error_is_logged_but_is_not_called_a_crash()
    {
        using var t = new TempDir();
        string path = CrashLog.Write(t.Dir, Thrown("quiet"), CrashLog.Kind.Background, Build, At, null)!;
        Assert.StartsWith("error-", Path.GetFileName(path));
        Assert.Null(CrashLog.TakeNotice(t.Dir));
        for (int i = 1; i < CrashLog.Keep + 3; i++)
            CrashLog.Write(t.Dir, Thrown("q" + i), CrashLog.Kind.Background, Build, At.AddSeconds(i), null);
        Assert.Equal(CrashLog.Keep, Directory.GetFiles(t.Dir, "error-*.log").Length);
    }
}
