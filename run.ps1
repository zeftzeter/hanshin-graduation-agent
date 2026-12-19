param(
    [ValidateSet('chat','check','api','demo','final','cases','conversation')][string]$Mode = 'chat',
    [ValidateSet('','A','B','C','D')][string]$Case = '',
    [string]$Student = 'student_001',
    [string]$Message = '',
    [switch]$Offline,
    [ValidateSet('local','cloud')][string]$Retrieval = 'local',
    [ValidateSet('ask','approve','reject','pause')][string]$Decision = 'ask',
    [switch]$Evidence
)
$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$localPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$coursePython = Join-Path (Split-Path $PSScriptRoot -Parent) 'py312\Scripts\python.exe'
$pythonPath = if (Test-Path -LiteralPath $localPython) { $localPython } elseif (Test-Path -LiteralPath $coursePython) { $coursePython } else { throw 'Python 가상환경이 필요합니다. README의 설치 순서를 따라 .venv를 생성하세요.' }
Push-Location $PSScriptRoot
try {
    if ($Mode -eq 'check') {
        & $pythonPath -X utf8 -m unittest discover -s tests -v
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        & $pythonPath -X utf8 check_environment.py
        exit $LASTEXITCODE
    }
    if ($Mode -eq 'api') {
        & $pythonPath -X utf8 check_environment.py --api
        exit $LASTEXITCODE
    }
    if ($Mode -eq 'conversation') {
        if ($Case -and $Case -notin @('B','D')) { throw '연속 대화는 B(항의 후 담당자 안내) 또는 D(미영광홍, 이해 후 마무리)를 선택하세요.' }
        if ($Decision -in @('reject','pause')) { throw '연속 대화는 -Decision ask 또는 approve를 사용하세요. ask에서 매 초안을 검토합니다.' }
        $conversationRetrieval = if ($PSBoundParameters.ContainsKey('Retrieval')) { $Retrieval } else { 'cloud' }
        $conversationArguments = @('-X','utf8','-u',(Join-Path $PSScriptRoot 'demo_conversation.py'),'--retrieval',$conversationRetrieval)
        if ($Offline) { $conversationArguments += '--offline' }
        if ($Decision -eq 'approve') { $conversationArguments += '--auto-approve' }
        if ($Case) { $conversationArguments += @('--case',$Case) }
        & $pythonPath @conversationArguments
        exit $LASTEXITCODE
    }
    if ($Mode -eq 'final') {
        if ($Case -and $Case -ne 'B') { throw '기말 값 변경 시연은 가상 사례 B를 사용하세요. 실제 사례 A 값은 변경하지 않습니다.' }
        if ($Decision -in @('reject','pause')) { throw '기말 시연은 -Decision ask 또는 approve를 사용하세요. ask에서는 각 초안을 승인/거절할 수 있습니다.' }
        $finalRetrieval = if ($PSBoundParameters.ContainsKey('Retrieval')) { $Retrieval } else { 'cloud' }
        $demoArguments = @('-X','utf8','-u',(Join-Path $PSScriptRoot 'demo_final.py'),'--retrieval',$finalRetrieval)
        if ($Offline) { $demoArguments += '--offline' }
        if ($Decision -eq 'approve') { $demoArguments += '--auto-approve' }
        if ($Case) { $demoArguments += @('--case',$Case) }
        & $pythonPath @demoArguments
        exit $LASTEXITCODE
    }
    $arguments = @('-X','utf8','-u',(Join-Path $PSScriptRoot 'project.py'),'--student',$Student,'--retrieval',$Retrieval,'--decision',$Decision)
    if ($Mode -eq 'cases' -and -not $Case) { $Case = 'B' }
    if ($Case) { $arguments += @('--case',$Case) }
    if ($Mode -eq 'demo' -and -not $Message) { $Message = '내 졸업요건 점검해줘. 졸업을 못할까 봐 불안해요.' }
    if ($Message) { $arguments += @('--message',$Message) }
    if ($Offline) { $arguments += '--offline' }
    if ($Evidence) { $arguments += '--evidence' }
    & $pythonPath @arguments
    exit $LASTEXITCODE
} finally { Pop-Location }
