// Aether Card Manager, GPL-3.0-or-later.
// What the online setup needs from SSH: the app connects with SSH.NET (SshNetConnector.cs), the tests with a made DreamPi.
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace VibeMenuCardManager.Core.Online.Setup;

public sealed record SshTarget(string Host, int Port, string User)
{
    public string Key => $"{Host.Trim().ToLowerInvariant()}:{Port}";
    public override string ToString() => Port == 22 ? Host : $"{Host}:{Port}";
}

public sealed record CommandResult(int ExitCode, string Output, string Error)
{
    public bool Ok => ExitCode == 0;
}

public interface ISshSession : IDisposable
{
    /// <summary>Runs a command; `stdin` is written and then closed, for sudo's password.</summary>
    Task<CommandResult> RunAsync(string command, byte[]? stdin = null, CancellationToken ct = default);
    /// <summary>Writes a file; a relative path starts in the home folder.</summary>
    Task UploadAsync(string path, byte[] data, CancellationToken ct = default);
}

public interface ISshConnector
{
    /// <summary>Connects and logs in. `acceptHostKey` sees the server's fingerprint before the password is sent; false ends
    /// it with SshHostKeyRejectedException.</summary>
    Task<ISshSession> ConnectAsync(SshTarget target, Secret password, Func<string, bool> acceptHostKey, CancellationToken ct = default);
}

public sealed class SshHostKeyRejectedException(string fingerprint) : Exception("host key not trusted: " + fingerprint)
{
    public string Fingerprint { get; } = fingerprint;
}

public sealed class SshAuthFailedException(string message) : Exception(message);

public sealed class SshUnreachableException(string message, Exception? inner = null) : Exception(message, inner);

/// <summary>A password for this session only: never saved or logged, wiped when disposed.</summary>
public sealed class Secret : IDisposable
{
    byte[] _bytes;

    public Secret(string? text) => _bytes = Encoding.UTF8.GetBytes(text ?? "");

    public bool IsEmpty => _bytes.Length == 0;

    /// <summary>A copy, which the caller must wipe after use.</summary>
    public byte[] Copy() => (byte[])_bytes.Clone();

    /// <summary>The password with a newline, for `sudo -S`.</summary>
    public byte[] Line()
    {
        var b = new byte[_bytes.Length + 1];
        _bytes.CopyTo(b, 0);
        b[^1] = (byte)'\n';
        return b;
    }

    /// <summary>Tests: true when `s` contains the password.</summary>
    public bool In(string s) => _bytes.Length > 0 && s.Contains(Encoding.UTF8.GetString(_bytes), StringComparison.Ordinal);

    public void Dispose()
    {
        CryptographicOperations.ZeroMemory(_bytes);
        _bytes = [];
    }
}

/// <summary>The fingerprints of the computers this PC trusts, in a file in the app-data folder.</summary>
public sealed class KnownHosts(string path)
{
    public string Path { get; } = path;

    public static string DefaultPath() => System.IO.Path.Combine(Backup.AppDataDir.Get(), "known-hosts.json");

    Dictionary<string, string> Read()
    {
        try
        {
            return File.Exists(Path) ? JsonSerializer.Deserialize<Dictionary<string, string>>(File.ReadAllText(Path)) ?? [] : [];
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException)
        {
            return [];
        }
    }

    public string? Get(SshTarget t) => Read().TryGetValue(t.Key, out var fp) ? fp : null;

    public void Remember(SshTarget t, string fingerprint)
    {
        var all = Read();
        all[t.Key] = fingerprint;
        if (System.IO.Path.GetDirectoryName(Path) is { Length: > 0 } dir) Directory.CreateDirectory(dir);
        File.WriteAllText(Path, JsonSerializer.Serialize(all, new JsonSerializerOptions { WriteIndented = true }));
    }
}
