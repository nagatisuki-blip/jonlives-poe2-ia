# piloto-combate.ps1 — reflexos rapidos DENTRO do PC (visao + reacao em ~150ms)
# Uso: escrever LIGADO em C:\Users\SEU_USUARIO\Muse\piloto-controle.txt e rodar a tarefa MusePilotoCombate.
# Para parar: escrever PARADO no mesmo arquivo (o piloto zera o controle e sai sozinho).
# O piloto NAO mexe em menus, waypoint, itens ou habilidades: so anda, ataca, bloqueia e bebe frasco.
# Ele escreve em controle-estado.txt, que o feeder persistente (MuseControlePersistente) aplica no controle virtual.

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms

$winCode = @"
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
public static class JanelaJogo {
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
    public static IntPtr AcharJogo() {
        foreach (var p in Process.GetProcessesByName("PathOfExileSteam")) {
            if (p.MainWindowHandle != IntPtr.Zero) return p.MainWindowHandle;
        }
        return IntPtr.Zero;
    }
    public static void AtivarJogo() {
        IntPtr h = AcharJogo();
        if (h != IntPtr.Zero) { ShowWindow(h, 9); SetForegroundWindow(h); }
    }
}
"@
Add-Type -TypeDefinition $winCode -Language CSharp

$museDir     = Join-Path $env:USERPROFILE 'Muse'
$estadoPath  = Join-Path $museDir 'controle-estado.txt'
$controlePath= Join-Path $museDir 'piloto-controle.txt'
$logPath     = Join-Path $museDir 'piloto-log.txt'

# ---- configuracao ----
# RUMO OPOSTO (mudado em 06/12/2026 ~22h36, a pedido do Joao): o rumo ESE (20000,-10000)
# meteu o personagem num bolso de ruinas muradas (print print-travado.jpg) — paredes a
# esquerda/direita e um Escaravelho Manchado em cima; a saida livre e para tras (SO, areia
# aberta em direcao ao Ponto de Rota). Sair do bolso primeiro; so depois reavaliar a rota.
$goalLX = -20000
$goalLY = 10000
$maxMinutos = 30
$tickMs = 100   # era 150 (ajuste 06/12/2026 ~22h32, a pedido do Joao: piloto mais rapido)

$rand = New-Object Random
$inicio = Get-Date
$hpSuave = 1.0
$hpAnt = 1.0
$ultDano = Get-Date
$ultFrascoVida = [DateTime]::MinValue
$ultFrascoMana = [DateTime]::MinValue
$ultSweep = Get-Date
$ultY = [DateTime]::MinValue
$ultRB = [DateTime]::MinValue
$mortesSeguidas = 0
$ultLog = Get-Date
$dirLX = $goalLX; $dirLY = $goalLY
$miniAnt = $null
$ultMiniTempo = Get-Date
$travadoDesde = $null
$desviarAte = [DateTime]::MinValue
$dirDesvioX = 0; $dirDesvioY = 0
$ladoDesvio = 1
$travadas = 0
$ultFoco = [DateTime]::MinValue
$contVidaBaixa = 0
$contManaBaixa = 0
$ultDiff = 99
$talvezTravado = $false
$ultSalto = [DateTime]::MinValue
# Rotacao de combate: TODOS os poderes da barra, em ciclo rapido.
# X=Golpe, Y=Pancada, RB=Esmaga-Ossos, B=Investida, LB=Salto, A=basico, LT=redemoinho (gatilho).
$passos = @(
    @{ b=16384; lt=0;   rt=0 },
    @{ b=32768; lt=0;   rt=0 },
    @{ b=512;   lt=0;   rt=0 },
    @{ b=8192;  lt=0;   rt=0 },
    @{ b=256;   lt=0;   rt=0 },
    @{ b=4096;  lt=0;   rt=0 },
    @{ b=0;     lt=255; rt=0 }
)
$rotIdx = 0

function Log($msg) {
    try { Add-Content -LiteralPath $logPath -Value ("{0:HH:mm:ss} {1}" -f (Get-Date), $msg) -Encoding UTF8 } catch {}
}
function Escrever-Estado($txt) {
    try { [System.IO.File]::WriteAllText($estadoPath, $txt) } catch {}
}
function Zero() { Escrever-Estado "0 0 0 0 0 0 0" }
function Beber-Frasco($tecla) {
    try {
        [JanelaJogo]::AtivarJogo()
        Start-Sleep -Milliseconds 120
        [System.Windows.Forms.SendKeys]::SendWait($tecla)
    } catch { }
}
function Ler-VidaMana {
    # Retorna @(hp, mana, mini) 0..1 a partir da area dos orbes (calibrado em prints reais).
    # mini = grade de brilho 72x45 (passo 20px) para detectar se o personagem esta andando ou travado numa parede.
    $bmp = New-Object System.Drawing.Bitmap(1440, 900, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    try { $g.CopyFromScreen(0, 0, 0, 0, $bmp.Size) } catch { $g.Dispose(); $bmp.Dispose(); return @(1.0, 1.0, $null) }
    $g.Dispose()
    $rect = New-Object System.Drawing.Rectangle(0, 0, 1440, 900)
    $data = $bmp.LockBits($rect, [System.Drawing.Imaging.ImageLockMode]::ReadOnly, [System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
    $stride = $data.Stride
    $bytes = New-Object byte[] ($stride * 900)
    [System.Runtime.InteropServices.Marshal]::Copy($data.Scan0, $bytes, 0, $bytes.Length)
    $bmp.UnlockBits($data)
    $bmp.Dispose()

    $cv = 0; $tv = 0
    for ($y = 690; $y -lt 860; $y += 3) {
        for ($x = 60; $x -lt 215; $x += 3) {
            $i = $y * $stride + $x * 3
            $b = $bytes[$i]; $gg = $bytes[$i + 1]; $r = $bytes[$i + 2]
            $tv++
            if ($r -gt 120 -and $gg -lt 90 -and $b -lt 90) { $cv++ }
        }
    }
    $cm = 0; $tm = 0
    for ($y = 690; $y -lt 860; $y += 3) {
        for ($x = 1225; $x -lt 1385; $x += 3) {
            $i = $y * $stride + $x * 3
            $b = $bytes[$i]; $gg = $bytes[$i + 1]; $r = $bytes[$i + 2]
            $tm++
            if ($b -gt 110 -and $r -lt 100 -and $gg -lt 150) { $cm++ }
        }
    }
    # Miniatura SO das bordas da tela (longe dos efeitos de ataque no centro):
    # faixa de cima (y=30, x 0..1100, fora do minimapa), coluna esquerda (x=20, y 100..700)
    # e coluna direita (x=1420, y 300..700). Andando, o mundo rola e as bordas mudam muito;
    # travado numa parede, as bordas ficam paradas (os ataques sao no centro e nao aparecem aqui).
    $bordas = New-Object System.Collections.Generic.List[int]
    for ($x = 0; $x -le 1100; $x += 20) { $bordas.Add($x); $bordas.Add(30) }
    for ($y = 100; $y -le 700; $y += 20) { $bordas.Add(20); $bordas.Add($y) }
    for ($y = 300; $y -le 700; $y += 20) { $bordas.Add(1420); $bordas.Add($y) }
    $mini = New-Object byte[] ($bordas.Count / 2)
    for ($k = 0; $k -lt $mini.Length; $k++) {
        $i = ($bordas[$k * 2 + 1]) * $stride + ($bordas[$k * 2]) * 3
        $mini[$k] = [byte](($bytes[$i] + $bytes[$i + 1] + $bytes[$i + 2]) / 3)
    }
    $hp = [Math]::Max(0.0, [Math]::Min(1.0, (($cv / $tv) - 0.016) / 0.164))
    $mana = [Math]::Max(0.0, [Math]::Min(1.0, (($cm / $tm) - 0.016) / 0.27))
    return @($hp, $mana, $mini)
}
function Esperar($ms) {
    # Espera em pedacos curtos, mas sem escrever estado (o ultimo estado continua valendo).
    $fim = (Get-Date).AddMilliseconds($ms)
    while ((Get-Date) -lt $fim) { Start-Sleep -Milliseconds 40 }
}

Log "piloto iniciado (FUGA SO $goalLX,$goalLY)"
try {
    while ($true) {
        $ctrl = ""
        try { $ctrl = (Get-Content -LiteralPath $controlePath -Raw).Trim() } catch { $ctrl = "" }
        if ($ctrl -ne "LIGADO") { Log "controle=$ctrl, parando"; break }
        if (((Get-Date) - $inicio).TotalMinutes -gt $maxMinutos) { Log "tempo maximo, parando"; break }

        $vm = Ler-VidaMana
        $hp = $vm[0]; $mana = $vm[1]
        $hpSuave = 0.7 * $hpSuave + 0.3 * $hp
        $agora = Get-Date

        # ---- deteccao de travado (andando mas a tela nao muda = parede na frente) ----
        # Compara a miniatura atual com a de ~1s atras; andando, o mundo rola e a diferenca e grande.
        $mini = $vm[2]
        if ($mini -ne $null -and $miniAnt -ne $null -and ((Get-Date) - $ultMiniTempo).TotalSeconds -gt 0.9) {
            $soma = 0
            for ($i = 0; $i -lt $mini.Length; $i++) { $soma += [Math]::Abs([int]$mini[$i] - [int]$miniAnt[$i]) }
            $diff = $soma / $mini.Length
            $ultDiff = $diff
            if ($diff -lt 8) { $talvezTravado = $true } else { $talvezTravado = $false }
            if ($diff -lt 5) {
                if ($travadoDesde -eq $null) { $travadoDesde = $agora }
                if ((($agora - $travadoDesde).TotalSeconds -gt 2) -and ($agora -gt $desviarAte)) {
                    # desvia 90 graus para o lado (alterna o lado a cada travada)
                    $travadas++
                    if ($ladoDesvio -gt 0) { $dirDesvioX = $goalLY; $dirDesvioY = -$goalLX } else { $dirDesvioX = -$goalLY; $dirDesvioY = $goalLX }
                    $ladoDesvio = -$ladoDesvio
                    $desviarAte = $agora.AddSeconds(4)
                    $travadoDesde = $null
                    Log ("travado numa parede (diff={0}), desviando para {1},{2} por 4s" -f [int]$diff, $dirDesvioX, $dirDesvioY)
                }
            } else {
                $travadoDesde = $null
            }
            $miniAnt = $mini; $ultMiniTempo = $agora
        } elseif ($mini -ne $null -and $miniAnt -eq $null) {
            $miniAnt = $mini; $ultMiniTempo = $agora
        }

        if ($hpSuave -lt 0.10) {
            $mortesSeguidas++
            if ($mortesSeguidas -ge 3) { Log "HP zerado varias vezes (morreu?), parando"; break }
        } else { $mortesSeguidas = 0 }

        if ($hp -lt ($hpAnt - 0.05)) { $ultDano = $agora }
        $hpAnt = $hp
        $tomandoDano = (($agora - $ultDano).TotalSeconds -lt 1.5)

        # ---- manter o jogo em primeiro plano (senao o controle virtual e ignorado) ----
        if (($agora - $ultFoco).TotalSeconds -gt 10) {
            $ultFoco = $agora
            try { [JanelaJogo]::AtivarJogo() } catch { }
        }

        # ---- frascos (humano bebe quando a vida/mana cai; exige 2 leituras seguidas para nao gastar a toa) ----
        # Vida: bebe a partir de 70% (era 55%) — ajuste 06/12/2026 a pedido do Joao: usar a pocao
        # de vida (slot 1, tecla "1" via SendKeys) quando a vida cair, sem esperar ficar critica.
        if ($hpSuave -lt 0.70) { $contVidaBaixa++ } else { $contVidaBaixa = 0 }
        if ($mana -lt 0.30) { $contManaBaixa++ } else { $contManaBaixa = 0 }
        if ($contVidaBaixa -ge 2 -and ($agora - $ultFrascoVida).TotalSeconds -gt 2.5) {
            Beber-Frasco "1"; $ultFrascoVida = $agora; $contVidaBaixa = 0; Log ("frasco de vida HP={0}%" -f [int]($hpSuave * 100))
        }
        if ($contManaBaixa -ge 2 -and ($agora - $ultFrascoMana).TotalSeconds -gt 2.5) {
            Beber-Frasco "2"; $ultFrascoMana = $agora; $contManaBaixa = 0; Log "frasco de mana"
        }

        # ---- defesa critica (recua mais cedo: 30% em vez de 25%) ----
        if ($hpSuave -lt 0.30) {
            Log ("CRITICO HP={0}%: recuando + bloqueando" -f [int]($hpSuave * 100))
            # pulo para tras (direcao oposta ao rumo) + bloqueio
            Escrever-Estado "15000 15000 0 0 256 0 0"
            Esperar 300
            Escrever-Estado "0 0 0 0 0 0 255"
            Esperar 500
            Zero
            if ($hpSuave -lt 0.18) {
                Log "HP muito baixo, recuando para o Ponto de Rota (NE) e parando"
                Escrever-Estado "20000 20000 0 0 0 0 0"
                Esperar 2000
                Zero
                break
            }
            Start-Sleep -Milliseconds $tickMs
            continue
        }

        # ---- recuperar escudo/vida parado quando seguro ----
        if ($hpSuave -lt 0.65 -and -not $tomandoDano -and ($agora - $ultDano).TotalSeconds -gt 4) {
            Zero
            Esperar 1000   # era 1500 — recupera escudo/vida parado por menos tempo
            Start-Sleep -Milliseconds $tickMs
            continue
        }

        # ---- lutar: tomou dano recente -> rotacao RAPIDA por TODOS os poderes ----
        # Um poder diferente a cada ~300ms: X, Y, RB, B, LB, A, LT em ciclo. Ataque rapido e variado.
        # Com vida baixa (<60%), bloqueia (RT) entre os ataques para reduzir o dano recebido.
        if ($tomandoDano -or $hpSuave -lt 0.70) {
            # Salto imediato para fechar a distancia quando comeca a tomar dano (ex. arqueiros a distancia):
            # pula para cima do inimigo em vez de ficar parado apanhando de longe.
            if ($tomandoDano -and ($agora - $ultSalto).TotalSeconds -gt 3) {
                Escrever-Estado ("{0} {1} 0 0 256 0 0" -f $dirLX, $dirLY)
                Esperar 350
                $ultSalto = $agora
            }
            $p = $passos[$rotIdx]; $rotIdx = ($rotIdx + 1) % $passos.Count
            Escrever-Estado ("{0} {1} 0 0 {2} {3} {4}" -f $dirLX, $dirLY, $p.b, $p.lt, $p.rt)
            Esperar (170 + $rand.Next(0, 80))   # era 220+rand(0,120) — rotacao de ataques mais rapida
            if ($hpSuave -lt 0.60) {
                Escrever-Estado ("{0} {1} 0 0 0 0 255" -f $dirLX, $dirLY)
                Esperar 250   # era 350
            }
            Zero
            Start-Sleep -Milliseconds (20 + $rand.Next(0, 40))   # era 40+rand(0,60)
            continue
        }

        # ---- explorar: andar em rajadas longas e diretas (menos pausa, mais velocidade) ----
        # Se estiver desviando de uma parede, usa a direcao do desvio em vez do rumo.
        $baseX = $goalLX; $baseY = $goalLY
        if ($agora -lt $desviarAte) { $baseX = $dirDesvioX; $baseY = $dirDesvioY }
        $jx = $baseX + $rand.Next(-1200, 1200)
        $jy = $baseY + $rand.Next(-1200, 1200)
        if ($rand.NextDouble() -lt 0.10) { $jx = $baseX + $rand.Next(-4000, 4000); $jy = $baseY + $rand.Next(-4000, 4000) }
        $jx = [Math]::Max(-20000, [Math]::Min(20000, $jx))
        $jy = [Math]::Max(-20000, [Math]::Min(20000, $jy))
        $dirLX = $jx; $dirLY = $jy
        $mag = 18000 + $rand.Next(0, 2000)
        $mx = [int]($jx * $mag / 20000); $my = [int]($jy * $mag / 20000)
        $dur = 2500 + $rand.Next(0, 1500)
        Escrever-Estado ("{0} {1} 0 0 0 0 0" -f $mx, $my)
        $fimAndar = (Get-Date).AddMilliseconds($dur)
        while ((Get-Date) -lt $fimAndar) {
            Start-Sleep -Milliseconds 120
            # varredura rapida: ataque em area enquanto anda (limpa o caminho), a cada ~1s.
            # So varre se tiver mana de sobra (preserva mana p/ luta de verdade) e se nao estiver travado.
            # Se talvez esteja travado numa parede, NAO ataca: economiza mana e deixa a tela limpa p/ detectar a travada.
            if ($mana -gt 0.40 -and -not $talvezTravado -and ((Get-Date) - $ultSweep).TotalSeconds -gt (0.8 + $rand.NextDouble() * 0.4)) {
                $ultSweep = Get-Date
                Escrever-Estado ("{0} {1} 0 0 32768 0 0" -f $mx, $my)
                Esperar (200 + $rand.Next(0, 80))
                Escrever-Estado ("{0} {1} 0 0 16384 0 0" -f $mx, $my)
                Esperar (200 + $rand.Next(0, 80))
                Escrever-Estado ("{0} {1} 0 0 512 0 0" -f $mx, $my)
                Esperar (200 + $rand.Next(0, 80))
                Escrever-Estado ("{0} {1} 0 0 0 0 0" -f $mx, $my)
            }
            $c2 = ""
            try { $c2 = (Get-Content -LiteralPath $controlePath -Raw).Trim() } catch { }
            if ($c2 -ne "LIGADO") { break }
        }
        Zero
        # pausa curta entre rajadas (andar mais, parar menos)
        Esperar (50 + $rand.Next(0, 80))   # era 100+rand(0,150)
        if ($rand.NextDouble() -lt 0.04) { Esperar 300 }

        if (((Get-Date) - $ultLog).TotalSeconds -gt 15) {
            $ultLog = Get-Date
            Log ("estado HP={0}% mana={1}% tomandoDano={2}" -f [int]($hpSuave * 100), [int]($mana * 100), $tomandoDano)
        }
        Start-Sleep -Milliseconds 50
    }
} catch {
    Log ("ERRO: " + $_.Exception.Message)
} finally {
    Zero
    Log "piloto encerrado"
}
