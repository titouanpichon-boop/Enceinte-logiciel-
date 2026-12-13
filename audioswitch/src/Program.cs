namespace AudioSwitch;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        // Une seule instance à la fois.
        using var mutex = new Mutex(true, @"Local\AudioSwitch-SingleInstance", out bool firstInstance);
        if (!firstInstance)
        {
            MessageBox.Show(
                "AudioSwitch est déjà lancé.\n\nSon icône se trouve près de l'horloge, en bas à droite "
                + "(cliquez sur la petite flèche ^ si vous ne la voyez pas).",
                "AudioSwitch", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }

        ApplicationConfiguration.Initialize();
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        Application.ThreadException += (_, e) =>
            MessageBox.Show("Erreur inattendue :\n\n" + e.Exception.Message, "AudioSwitch",
                MessageBoxButtons.OK, MessageBoxIcon.Warning);

        Application.Run(new TrayApp());
    }
}
