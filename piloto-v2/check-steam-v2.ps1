# Confere o Steam Input do PoE 2 (app 2694490) no localconfig.vdf
$caminho = 'C:\Program Files (x86)\Steam\userdata\SEU_STEAM_USER_ID\config\localconfig.vdf'
$txt = Get-Content $caminho -Raw
$m = [regex]::Match($txt, '"2694490"\s*\{([^}]*)\}', [System.Text.RegularExpressions.RegexOptions]::Singleline)
if ($m.Success) {
    Write-Output '--- bloco apps/2694490 ---'
    Write-Output $m.Groups[1].Value
    if ($m.Groups[1].Value -match 'UseSteamControllerConfig"\s+"0"') { Write-Output 'RESULTADO: Steam Input DESATIVADO (0) - OK' }
    elseif ($m.Groups[1].Value -match 'UseSteamControllerConfig') { Write-Output 'RESULTADO: UseSteamControllerConfig PRESENTE mas nao e 0 - PROBLEMA' }
    else { Write-Output 'RESULTADO: sem UseSteamControllerConfig no bloco - padrao Steam (pode engolir o ViGEm)' }
} else {
    Write-Output 'bloco 2694490 nao encontrado no localconfig.vdf'
    $n = ($txt | Select-String -Pattern 'UseSteamControllerConfig' -AllMatches).Matches.Count
    Write-Output ("ocorrencias de UseSteamControllerConfig no arquivo: {0}" -f $n)
}
