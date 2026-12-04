param(
    [Parameter(Mandatory = $true)][string]$Docx,
    [Parameter(Mandatory = $true)][string]$Pdf
)
# Open the .docx in Word, update every field (TOC, lists of figures/tables, page numbers), save, export PDF.
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx, $false, $false)
    for ($pass = 1; $pass -le 3; $pass++) {
        $null = $doc.Fields.Update()
        foreach ($toc in $doc.TablesOfContents) { $null = $toc.Update() }
        $null = $doc.Repaginate()
    }
    foreach ($toc in $doc.TablesOfContents) { $null = $toc.UpdatePageNumbers() }
    $doc.Save()
    # 17 = wdExportFormatPDF; 0 = optimise for print; 1 = create bookmarks from headings
    $doc.ExportAsFixedFormat($Pdf, 17, $false, 0, 0, 1, 1, 0, $true, $true, 1)
    $pages = $doc.ComputeStatistics(2)
    Write-Output "pages=$pages tocs=$($doc.TablesOfContents.Count)"
    $doc.Close($false)
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
