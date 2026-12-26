# 1. Récupérer le code
git clone --branch claude/elegant-volta-la23x7 https://github.com/IsmailFD478/predictive-maintenance-agent.git
cd predictive-maintenance-agent
# 2. Contrôler le paquet privé
$zip = 'C:\chemin\SCANIA_DEPLOYMENT_INPUTS.zip'
Get-FileHash $zip -Algorithm SHA256
# 3. Installer les dépendances verrouillées, puis la pile
uv sync --frozen
uv run --frozen python -m scripts.scania_deploy --bundle $zip --vehicles 6 --project scania-deployment-final-integrated
