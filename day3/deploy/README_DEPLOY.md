# Deploy the 3-agent analyzer to AKS (trainer, Cloud Shell, ~20 min, most of it waiting)

Files: `api.py` (FastAPI), `Dockerfile`, `requirements-api.txt`, `k8s.yaml`. The image has no keys: they come from a Kubernetes Secret.

```bash
# 0. names (ACR name: lowercase letters/digits, must be unique in Azure)
RG=rg-ey-aks; LOC=centralindia; AKS=ey-aks; ACR=eyagents$RANDOM; echo $ACR

# 1. resource group, registry, cluster (2 small nodes), cluster login
az group create -n $RG -l $LOC -o none
az acr create -g $RG -n $ACR --sku Basic -o none
az aks create -g $RG -n $AKS --node-count 2 --node-vm-size Standard_B2s --attach-acr $ACR --generate-ssh-keys -o none
az aks get-credentials -g $RG -n $AKS --overwrite-existing

# 2. build the image in Azure (no Docker needed), from the repo folder
cd ~ && rm -rf EY_GENAI_DEC26 && git clone https://github.com/askanilkumar/EY_GENAI_DEC26
cd ~/EY_GENAI_DEC26 && az acr build -r $ACR -t meridian-analyzer:v1 -f day3/deploy/Dockerfile .

# 3. keys as a Secret (same file you push to the VMs; KEY=value lines, no quotes), then deploy
kubectl create secret generic lab-env --from-env-file=$HOME/secrets/lab.env
sed "s/ACRNAME/$ACR/" day3/deploy/k8s.yaml | kubectl apply -f -
kubectl get pods -w                       # wait for 2/2 Running (Ctrl+C)
kubectl get svc meridian-analyzer         # EXTERNAL-IP → share  http://<EXTERNAL-IP>  in chat
curl http://<EXTERNAL-IP>/health
```

## Live demos (2 min each)
```bash
kubectl scale deployment meridian-analyzer --replicas=3 && kubectl get pods        # scale out
kubectl delete pod <one-pod-name> && kubectl get pods -w                           # self-healing
# zero-downtime release: build v2, roll it out, participants watch "version" in /health change
az acr build -r $ACR -t meridian-analyzer:v2 -f day3/deploy/Dockerfile .
kubectl set image deployment/meridian-analyzer api=$ACR.azurecr.io/meridian-analyzer:v2
kubectl set env deployment/meridian-analyzer APP_VERSION=v2 && kubectl rollout status deployment/meridian-analyzer
kubectl logs deployment/meridian-analyzer --tail=20                                 # the request log
```

## After class (stop the cost)
```bash
az group delete -n rg-ey-aks --yes --no-wait
```

If `az aks create` fails on quota or size: use `--node-vm-size Standard_B2ms` or `--node-count 1`.
If the Secret changes: `kubectl delete secret lab-env`, create it again, then `kubectl rollout restart deployment/meridian-analyzer`.
