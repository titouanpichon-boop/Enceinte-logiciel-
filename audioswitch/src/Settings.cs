using System.Text.Json;
using System.Text.Json.Serialization;

namespace AudioSwitch;

public enum AudioMode { Speakers, Headset }

/// <summary>Référence à un périphérique : l'identifiant, et le nom pour le retrouver si l'identifiant change.</summary>
public sealed class DeviceRef
{
    public string? Id { get; set; }
    public string? Name { get; set; }

    public static DeviceRef? From(AudioDevice? d) => d == null ? null : new DeviceRef { Id = d.Id, Name = d.Name };
}

/// <summary>Réglages, enregistrés dans AudioSwitch.json à côté de l'exe.</summary>
public sealed class AppSettings
{
    public DeviceRef? Speakers { get; set; }
    /// <summary>Micro à mettre en mode Enceintes ; null = ne pas changer le micro.</summary>
    public DeviceRef? SpeakersMic { get; set; }
    public DeviceRef? HeadsetOutput { get; set; }
    public DeviceRef? HeadsetMic { get; set; }
    public string Hotkey { get; set; } = "Ctrl+Alt+H";
    public bool ShowNotifications { get; set; } = true;
    public AudioMode LastMode { get; set; } = AudioMode.Speakers;

    private const string FileName = "AudioSwitch.json";

    private static readonly JsonSerializerOptions JsonOptions = new()
    {
        WriteIndented = true,
        Converters = { new JsonStringEnumConverter() },
    };

    /// <summary>Dossier de l'exe (fichier portable).</summary>
    private static string ExeDirFile =>
        Path.Combine(Path.GetDirectoryName(Environment.ProcessPath) ?? AppContext.BaseDirectory, FileName);

    /// <summary>Repli si le dossier de l'exe n'est pas modifiable (ex. Program Files).</summary>
    private static string AppDataFile =>
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "AudioSwitch", FileName);

    public static string CurrentPath { get; private set; } = ExeDirFile;

    public static AppSettings Load(out bool firstRun)
    {
        foreach (var path in new[] { ExeDirFile, AppDataFile })
        {
            if (!File.Exists(path)) continue;
            try
            {
                var s = JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(path), JsonOptions);
                if (s != null)
                {
                    CurrentPath = path;
                    firstRun = false;
                    return s;
                }
            }
            catch
            {
                // Fichier abîmé : on repart des valeurs par défaut.
            }
        }
        firstRun = true;
        return new AppSettings();
    }

    public void Save()
    {
        string json = JsonSerializer.Serialize(this, JsonOptions);
        try
        {
            File.WriteAllText(CurrentPath, json);
        }
        catch (Exception e) when (e is UnauthorizedAccessException or IOException)
        {
            if (CurrentPath == AppDataFile) throw;
            Directory.CreateDirectory(Path.GetDirectoryName(AppDataFile)!);
            File.WriteAllText(AppDataFile, json);
            CurrentPath = AppDataFile;
        }
    }

    /// <summary>Premier lancement : présélectionne le casque Razer BlackShark et les enceintes.</summary>
    public void AutoDetect()
    {
        var outputs = CoreAudio.GetActiveDevices(DataFlow.Render);
        var mics = CoreAudio.GetActiveDevices(DataFlow.Capture);

        HeadsetOutput = DeviceRef.From(PickHeadset(outputs));
        HeadsetMic = DeviceRef.From(PickHeadset(mics));

        string? defaultOut = CoreAudio.GetDefaultId(DataFlow.Render, Role.Console);
        var speakers = outputs.FirstOrDefault(d => d.Id == defaultOut && !IsHeadsetName(d.Name))
                       ?? outputs.FirstOrDefault(d => !IsHeadsetName(d.Name));
        Speakers = DeviceRef.From(speakers);
        SpeakersMic = null;
    }

    public static bool IsHeadsetName(string name) =>
        name.Contains("BlackShark", StringComparison.OrdinalIgnoreCase)
        || name.Contains("Razer", StringComparison.OrdinalIgnoreCase);

    private static AudioDevice? PickHeadset(List<AudioDevice> list) =>
        list.FirstOrDefault(d => d.Name.Contains("BlackShark", StringComparison.OrdinalIgnoreCase))
        ?? list.FirstOrDefault(d => d.Name.Contains("Razer", StringComparison.OrdinalIgnoreCase));
}
