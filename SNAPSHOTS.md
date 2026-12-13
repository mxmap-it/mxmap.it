# Snapshot settimanali dei dati

Ogni domenica il progetto pubblica uno snapshot **completo** dei suoi dati, prove comprese: chiunque può scaricarlo e
rifare tutto sul proprio server (decisione di Fabio, 13/12/2026). Nessun dato personale nei dati (solo record DNS pubblici e domini di enti). Pulizia automatica comunque attiva: IP di uscita della linea di casa e chiavi private. Lo snapshot si fa con
`scripts/snapshot.py`, la configurazione è `pipeline/snapshot.json`, la pipeline è descritta in
[pipeline/PIPELINE.md](pipeline/PIPELINE.md).

## Replica dell'ultima settimana

```
curl -fsSLO https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap/replica.sh
bash replica.sh https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap 2026-W50 ./mxmap
```

Lo script scarica il manifest e i pacchetti, verifica lo sha256 di ognuno ed estrae i file al loro posto; si può
interrompere e riprendere. Servono curl, sha256sum, zstd, tar e python3.

## Settimane disponibili

| settimana | creato | dimensione | pacchetti | commit del codice | file |
|---|---|---:|---:|---|---|
| 2026-W50 | 2026-12-13 | 0.05 GB | 28 | `33af04f880` | [manifest](https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap/2026-W50/manifest.json) · [replica](https://visibilita.51-158-36-151.sslip.io/snapshots/mxmap/2026-W50/REPLICA.md) |

Si tiene solo l'ultima settimana (decisione di Fabio, 13/12/2026): basta per la redistribuzione, e la storia dei dati è comunque su GitHub, dove la nightly committa i dati a ogni run riuscito (`git log -- data.json`). Per una settimana passata: clone del repo al commit di quella data.
