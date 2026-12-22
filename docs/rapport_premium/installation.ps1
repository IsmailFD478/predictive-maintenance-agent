$depot = 'https://github.com/IsmailFD478/predictive-maintenance-agent.git'
$zip = 'C:\chemin\SCANIA_DEPLOYMENT_INPUTS.zip'
$projet = 'scania-deployment-final-integrated'
git clone --branch userhilal/scania-final-integration $depot
cd predictive-maintenance-agent
Get-FileHash $zip -Algorithm SHA256
uv sync --frozen
uv run --frozen python -m scripts.scania_deploy --bundle $zip --vehicles 6 --project $projet
curl.exe -sS http://127.0.0.1:18002/health
