SUPER DINAMIKO
Curaçao album cover scraper

1. Right-click the ZIP and choose Extract All.
2. Open the extracted folder. Double-click START_WINDOWS.bat.
3. Open Covers when it appears. Open any JPG with Windows Photos and use the
   arrow keys to browse that folder, or add Covers as a folder in Photos.

The package includes a runtime for 64-bit Windows 10 and 11. It needs an
internet connection. On the first run it downloads an 85 MB outfit model.
The script is visible in the command window and opens the Covers folder
when it finishes. On an interrupted run, open Covers yourself or start again.

WHAT YOU GET

  Covers/Likely outfits   Photos where the model thinks clothes are visible.
  Covers/Review           Borderline images, including close-ups and drawings.
  Covers/album_covers.csv Release, year, filename, source and Papiamentu evidence.
  Covers/search_log.txt   Source or download errors from the most recent run.

Use the folders as a first pass. The model can miss clothes in old scans,
heavy graphics or group pictures. It skips an image only when art, text or
objects without people score substantially higher. If the model is offline,
new images go to Review. The next successful run checks those images again.
The app analyzes covers locally and does not assign clothing types.

Images are saved as JPGs with filenames beginning with the source's release
year when available. Identical decoded images share a file. The CSV retains
the release rows that share it and includes items with a missing cover.
Artwork can differ by edition. The CSV has a release year and, when known,
the recording years. Those are separate clues for dating what people wore.

FIND MORE

The starter artists include bands and solo acts with Curaçao roots and
evidence of Papiamentu repertoire, including diaspora. The CSV says when
language evidence comes from the artist's repertoire or track titles. A
mixed-language record from an included artist can still have a useful cover.

FIND_MORE_WINDOWS.bat checks the next 160 public artist pages on Skempi for
a Curaçao connection and Papiamentu. It looks at bios, album and track
titles, so it can miss artists with sparse pages. You can rerun it to check
more pages. If you know an artist who is missing, paste a public album or
artist link into Add_Skempi_links.txt and run START_WINDOWS.bat again.

The starter archive also lists older archival leads and newer releases from
artist or label sites. The 1950s are sparse, especially original illustrated
or photographic sleeves. The artist and archive lists are starting points.

KEEPING YOUR RESULTS

Leave the Covers folder in place to resume with the same catalogue. You can
copy your picks to a separate folder for your own fashion categorization.
Close album_covers.csv before your next run if you have the file open in Excel.

Model used for the visual check: OpenAI CLIP ViT-B/32, quantized ONNX build by
Xenova (MIT license). Package and runtime notices are in runtime/.
https://huggingface.co/Xenova/clip-vit-base-patch32

If the outfit check reports a missing DLL on Windows, it may need the x64
Microsoft Visual C++ Redistributable. The cover downloads can still run.
https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist
