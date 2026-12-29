// Aether Card Manager, GPL-3.0-or-later.
// The online setup's SSH connection through SSH.NET; the host key is shown to the player before the password is sent.
using System.Net.Sockets;
using Renci.SshNet;
using Renci.SshNet.Common;
using VibeMenuCardManager.Core.Online.Setup;

namespace VibeMenuCardManager.UI;

public sealed class SshNetConnector : ISshConnector
{
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(10);

    public Task<ISshSession> ConnectAsync(SshTarget target, Secret password, Func<string, bool> acceptHostKey, CancellationToken ct = default) =>
        Task.Run<ISshSession>(() =>
        {
            var pw = password.Copy();
            try
            {
                var info = new ConnectionInfo(target.Host, target.Port, target.User, new PasswordAuthenticationMethod(target.User, pw)) { Timeout = Timeout };
                var ssh = new SshClient(info);
                var sftp = new SftpClient(info);
                string? rejected = null;
                void Check(object? _, HostKeyEventArgs e)
                {
                    string fp = "SHA256:" + e.FingerPrintSHA256;
                    e.CanTrust = acceptHostKey(fp);
                    if (!e.CanTrust) rejected = fp;
                }
                ssh.HostKeyReceived += Check;
                sftp.HostKeyReceived += Check;
                try
                {
                    ssh.Connect();
                    sftp.Connect();
                }
                catch (Exception) when (rejected != null)
                {
                    ssh.Dispose(); sftp.Dispose();
                    throw new SshHostKeyRejectedException(rejected);
                }
                catch (SshAuthenticationException e)
                {
                    ssh.Dispose(); sftp.Dispose();
                    throw new SshAuthFailedException(e.Message);
                }
                catch (Exception e) when (e is SocketException or SshConnectionException or SshOperationTimeoutException or TimeoutException or IOException)
                {
                    ssh.Dispose(); sftp.Dispose();
                    throw new SshUnreachableException(e.Message.TrimEnd('.') + ".", e);
                }
                return new Session(ssh, sftp);
            }
            finally { Array.Clear(pw); }
        }, ct);

    sealed class Session(SshClient ssh, SftpClient sftp) : ISshSession
    {
        public async Task<CommandResult> RunAsync(string command, byte[]? stdin = null, CancellationToken ct = default)
        {
            using var cmd = ssh.CreateCommand(command);
            cmd.CommandTimeout = TimeSpan.FromMinutes(5);
            var run = cmd.ExecuteAsync(ct);
            if (stdin != null)
            {
                using var input = cmd.CreateInputStream();
                await input.WriteAsync(stdin, ct);
            }
            await run;
            return new CommandResult(cmd.ExitStatus ?? -1, cmd.Result, cmd.Error);
        }

        public Task UploadAsync(string path, byte[] data, CancellationToken ct = default) =>
            Task.Run(() => sftp.WriteAllBytes(path, data), ct);

        public void Dispose()
        {
            sftp.Dispose();
            ssh.Dispose();
        }
    }
}
