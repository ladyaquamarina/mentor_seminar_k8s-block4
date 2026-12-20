# Отчёт. Хранение данных

## 01–03. Volumes

Без тома история находится в записываемом слое контейнера, исчезающем при пересоздании контейнера или Pod. Рестарт контейнера и удаление Pod имеют разный жизненный цикл. emptyDir создаётся для конкретного Pod, переживает рестарт контейнера, но удаляется с Pod (в том числе при rollout). Подходит для кэша и временных файлов между контейнерами. hostPath монтирует каталог узла, поэтому данные переживают смену Pod на том же узле. На другом узле будет содержимое его каталога. hostPath даёт доступ к файловой системе узла и привязывает приложение к конкретному узлу; подходит, например, для агента сбора логов.

## 04–06. PV, PVC, StorageClass

PV — ресурс хранилища, PVC — заявка в namespace. Binding учитывает класс, объём, режим доступа и доступность; 10 GiB не поместятся в PV 1 GiB. Разделение PVC/PV отделяет роль администратора от разработчика. При Retain после удаления PVC PV получает Released и хранит claimRef, чтобы не раскрыть данные другим пользователям. После проверки и очистки администратор может удалить claimRef для повторного связывания. Динамический provisioner стандартного StorageClass создаёт PV по PVC. Политика Delete обычно удаляет PV и хранилище после удаления PVC. Если StorageClass fast-ssd не существует, PVC останется Pending с событиями provisioning.

## 07–08. Режимы доступа и Deployment

RWO означает read-write с одного узла, поэтому два Pod одного узла могут использовать один PV. При облачном диске на разных узлах возможен Multi-Attach. Конкурентная запись в один файл требует синхронизации, иначе строки и данные могут повреждаться. У Deployment имена Pod непостоянны, нет индивидуальной связи реплика-диск, отсутствует гарантированный порядок запуска. Для реплик БД каждому экземпляру нужны собственное хранилище и идентичность.

## 09–10. StatefulSet

volumeClaimTemplates создаёт PVC для каждого ordinal. Имя `data-calc-1` состоит из имени шаблона, StatefulSet и номера Pod. OrderedReady запускает реплики последовательно и важен для формирования кворума и инициализации. PVC сохраняются по умолчанию при удалении StatefulSet, защищая данные от случайного удаления. После восстановления calc-1 использует тот же data-calc-1. DNS `calc-0.calc-headless.demo.svc.cluster.local` адресует конкретный экземпляр через headless Service, а обычный ClusterIP балансирует на готовые адреса.

## 11. Инцидент

| Симптом | Причина | Исправление |
|---|---|---|
| PVC Pending | storageClassName fast-ssd отсутствует | standard; пересоздать непригодный PVC |
| Нет endpoints | Service выбирает app: calc-app | app: calc |
| История исчезает | том смонтирован /var/data, приложение пишет /data | mountPath /data |

## 12. Челлендж

Проверяю сначала PVC/PV и Events, затем контейнер и путь записи, затем Service. Describe информативнее get для Pending: показывает причину. Путь из `/stats` сверяется с volumeMounts. Финальные StatefulSet с двумя репликами, liveness и PVC 100Mi класса standard и headless Service находятся в templates/final.

## Практические результаты

Испытательный namespace: `k8s-homework-4`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

```text
$ kubectl create namespace k8s-homework-4
namespace/k8s-homework-4 created
```

Манифест `templates/deployment-v4.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
deployment.apps/calc-app created
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 0 of 1 updated replicas are available...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-bf76ff98d-skj99","result":49.0}
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-bf76ff98d-skj99"}
```

```text
$ kubectl -n k8s-homework-4 delete pod calc-app-bf76ff98d-skj99
pod "calc-app-bf76ff98d-skj99" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":0,"data_dir":"/data","file_exists":false,"history_file":"/data/history.log","hostname":"calc-app-bf76ff98d-zwc9k"}
```

Манифест `templates/deployment-emptydir.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-dffb8d6f7-dtgcq","result":49.0}
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-dffb8d6f7-dtgcq"}
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/crash', timeout=6).read().decode()) (exit 137)
command terminated with exit code 137
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-dffb8d6f7-dtgcq"}
```

```text
$ kubectl -n k8s-homework-4 delete pod calc-app-bf76ff98d-zwc9k
pod "calc-app-bf76ff98d-zwc9k" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-dffb8d6f7-dtgcq"}
```

Манифест `templates/deployment-hostpath.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-6ffcd696fd-jjv2s","result":49.0}
```

```text
$ kubectl -n k8s-homework-4 delete pod calc-app-6ffcd696fd-jjv2s
pod "calc-app-6ffcd696fd-jjv2s" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-6ffcd696fd-jrcft"}
```

Манифест `templates/pv.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
persistentvolume/calc-pv created
```

Манифест `templates/pvc.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
persistentvolumeclaim/data-pvc created
```

Манифест `templates/deployment-pvc.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
deployment.apps/calc-app configured
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
Waiting for deployment "calc-app" rollout to finish: 1 old replicas are pending termination...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 get pv,pvc
NAME                                                        CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS   CLAIM                           STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
persistentvolume/calc-pv                                    1Gi        RWO            Retain           Bound    k8s-homework-4/data-pvc                        <unset>                          1s
persistentvolume/pvc-2645015e-5b00-4a87-b8b2-49975afad2ae   100Mi      RWO            Delete           Bound    k8s-homework-6/calc-prod-calc   standard       <unset>                          7s

NAME                             STATUS   VOLUME    CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-pvc   Bound    calc-pv   1Gi        RWO                           <unset>                 1s
```

```text
$ kubectl -n k8s-homework-4 exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-547b5b4558-nlwn2","result":49.0}
```

```text
$ kubectl -n k8s-homework-4 delete deployment calc-app --ignore-not-found --wait=true
deployment.apps "calc-app" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 delete pvc data-pvc
persistentvolumeclaim "data-pvc" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 get pv
NAME                                       CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS     CLAIM                           STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
calc-pv                                    1Gi        RWO            Retain           Released   k8s-homework-4/data-pvc                        <unset>                          33s
pvc-2645015e-5b00-4a87-b8b2-49975afad2ae   100Mi      RWO            Delete           Bound      k8s-homework-6/calc-prod-calc   standard       <unset>                          39s
```

Манифест `templates/pvc-dynamic.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
persistentvolumeclaim/data-dynamic created
```

```text
$ kubectl -n k8s-homework-4 get pvc,pv
NAME                                 STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-dynamic   Bound    pvc-937bfab8-0ffa-4919-9fb0-cb66c60076fe   100Mi      RWO            standard       <unset>                 0s

NAME                                                        CAPACITY   ACCESS MODES   RECLAIM POLICY   STATUS     CLAIM                           STORAGECLASS   VOLUMEATTRIBUTESCLASS   REASON   AGE
persistentvolume/calc-pv                                    1Gi        RWO            Retain           Released   k8s-homework-4/data-pvc                        <unset>                          33s
persistentvolume/pvc-2645015e-5b00-4a87-b8b2-49975afad2ae   100Mi      RWO            Delete           Bound      k8s-homework-6/calc-prod-calc   standard       <unset>                          39s
persistentvolume/pvc-937bfab8-0ffa-4919-9fb0-cb66c60076fe   100Mi      RWO            Delete           Bound      k8s-homework-4/data-dynamic     standard       <unset>                          0s
```

```text
$ kubectl -n k8s-homework-4 apply -f -
deployment.apps/calc-app created
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 0 of 1 updated replicas are available...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 scale deploy/calc-app --replicas=2
deployment.apps/calc-app scaled
```

```text
$ kubectl -n k8s-homework-4 rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 1 of 2 updated replicas are available...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4 exec calc-app-794f7d67f6-mj7v9 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-794f7d67f6-mj7v9","result":42.0}
```

```text
$ kubectl -n k8s-homework-4 exec calc-app-794f7d67f6-xqbcp -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-app-794f7d67f6-xqbcp","result":42.0}
```

```text
$ kubectl -n k8s-homework-4 exec calc-app-794f7d67f6-mj7v9 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/history', timeout=6).read().decode())
{"count":2,"last":["2026-12-20T20:12:58 calc-app-794f7d67f6-mj7v9 mul 6.0 7.0 = 42.0","2026-12-20T20:12:58 calc-app-794f7d67f6-xqbcp mul 6.0 7.0 = 42.0"]}
```

```text
$ kubectl -n k8s-homework-4 delete deployment calc-app --ignore-not-found --wait=true
deployment.apps "calc-app" deleted from k8s-homework-4 namespace
```

Манифест `templates/statefulset.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
statefulset.apps/calc created
```

Манифест `templates/service-headless.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
Warning: spec.SessionAffinity is ignored for headless services
service/calc-headless created
```

```text
$ kubectl -n k8s-homework-4 rollout status statefulset/calc --timeout=150s
Waiting for 3 pods to be ready...
Waiting for 2 pods to be ready...
Waiting for 2 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
partitioned roll out complete: 3 new pods have been updated...
```

```text
$ kubectl -n k8s-homework-4 get pods,pvc
NAME                            READY   STATUS        RESTARTS   AGE
pod/calc-0                      1/1     Running       0          4s
pod/calc-1                      1/1     Running       0          2s
pod/calc-2                      1/1     Running       0          1s
pod/calc-app-794f7d67f6-mj7v9   1/1     Terminating   0          7s
pod/calc-app-794f7d67f6-xqbcp   1/1     Terminating   0          5s

NAME                                 STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-calc-0    Bound    pvc-f392ac24-ea20-4bb9-9bfa-3146c1cfb85f   100Mi      RWO            standard       <unset>                 4s
persistentvolumeclaim/data-calc-1    Bound    pvc-bdfde85e-d031-4e73-a6ed-7d498ffe37be   100Mi      RWO            standard       <unset>                 2s
persistentvolumeclaim/data-calc-2    Bound    pvc-ce2021be-e9cd-48dc-9ce7-501bb99dd4ff   100Mi      RWO            standard       <unset>                 1s
persistentvolumeclaim/data-dynamic   Bound    pvc-937bfab8-0ffa-4919-9fb0-cb66c60076fe   100Mi      RWO            standard       <unset>                 7s
```

```text
$ kubectl -n k8s-homework-4 exec calc-1 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-1","result":49.0}
```

```text
$ kubectl -n k8s-homework-4 exec calc-1 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-1"}
```

```text
$ kubectl -n k8s-homework-4 delete pod calc-1
pod "calc-1" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 wait --for=condition=Ready pod/calc-1 --timeout=90s
pod/calc-1 condition met
```

```text
$ kubectl -n k8s-homework-4 exec calc-1 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-1"}
```

```text
$ kubectl -n k8s-homework-4 delete statefulset calc
statefulset.apps "calc" deleted from k8s-homework-4 namespace
```

```text
$ kubectl -n k8s-homework-4 get pvc
NAME           STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
data-calc-0    Bound    pvc-f392ac24-ea20-4bb9-9bfa-3146c1cfb85f   100Mi      RWO            standard       <unset>                 37s
data-calc-1    Bound    pvc-bdfde85e-d031-4e73-a6ed-7d498ffe37be   100Mi      RWO            standard       <unset>                 35s
data-calc-2    Bound    pvc-ce2021be-e9cd-48dc-9ce7-501bb99dd4ff   100Mi      RWO            standard       <unset>                 34s
data-dynamic   Bound    pvc-937bfab8-0ffa-4919-9fb0-cb66c60076fe   100Mi      RWO            standard       <unset>                 40s
```

Манифест `templates/final/statefulset.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
statefulset.apps/calc created
```

Манифест `templates/final/service.yaml`

```text
$ kubectl -n k8s-homework-4 apply -f -
service/calc-headless unchanged
```

```text
$ kubectl -n k8s-homework-4 rollout status statefulset/calc --timeout=150s
Waiting for 2 pods to be ready...
Waiting for 2 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
partitioned roll out complete: 2 new pods have been updated...
```

```text
$ kubectl -n k8s-homework-4 get pods,pvc
NAME         READY   STATUS    RESTARTS   AGE
pod/calc-0   1/1     Running   0          2s
pod/calc-1   1/1     Running   0          1s

NAME                                 STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-calc-0    Bound    pvc-f392ac24-ea20-4bb9-9bfa-3146c1cfb85f   100Mi      RWO            standard       <unset>                 80s
persistentvolumeclaim/data-calc-1    Bound    pvc-bdfde85e-d031-4e73-a6ed-7d498ffe37be   100Mi      RWO            standard       <unset>                 78s
persistentvolumeclaim/data-calc-2    Bound    pvc-ce2021be-e9cd-48dc-9ce7-501bb99dd4ff   100Mi      RWO            standard       <unset>                 77s
persistentvolumeclaim/data-dynamic   Bound    pvc-937bfab8-0ffa-4919-9fb0-cb66c60076fe   100Mi      RWO            standard       <unset>                 83s
```

```text
$ kubectl -n k8s-homework-4 exec calc-1 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-1"}
```

Испытательный namespace: `k8s-homework-4-emptydir`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

```text
$ kubectl create namespace k8s-homework-4-emptydir
namespace/k8s-homework-4-emptydir created
```

Манифест `templates/deployment-emptydir.yaml`

```text
$ kubectl -n k8s-homework-4-emptydir apply -f -
deployment.apps/calc-app created
```

```text
$ kubectl -n k8s-homework-4-emptydir rollout status deployment/calc-app --timeout=150s
Waiting for deployment "calc-app" rollout to finish: 0 out of 1 new replicas have been updated...
Waiting for deployment "calc-app" rollout to finish: 0 of 1 updated replicas are available...
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4-emptydir exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=7&b=7', timeout=6).read().decode())
{"hostname":"calc-app-dffb8d6f7-g6l7w","result":49.0}
```

```text
$ kubectl -n k8s-homework-4-emptydir exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-app-dffb8d6f7-g6l7w"}
```

```text
$ kubectl -n k8s-homework-4-emptydir delete pod calc-app-dffb8d6f7-g6l7w --wait=true
pod "calc-app-dffb8d6f7-g6l7w" deleted from k8s-homework-4-emptydir namespace
```

```text
$ kubectl -n k8s-homework-4-emptydir rollout status deployment/calc-app --timeout=150s
deployment "calc-app" successfully rolled out
```

```text
$ kubectl -n k8s-homework-4-emptydir get pods
NAME                       READY   STATUS    RESTARTS   AGE
calc-app-dffb8d6f7-l4tv4   1/1     Running   0          33s
```

```text
$ kubectl -n k8s-homework-4-emptydir exec deploy/calc-app -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":0,"data_dir":"/data","file_exists":false,"history_file":"/data/history.log","hostname":"calc-app-dffb8d6f7-l4tv4"}
```

Испытательный namespace: `k8s-homework-4-incident`. Ниже — фактические команды и их выводы; ненулевой exit означает ошибку или ожидаемый отказ при эксперименте.

```text
$ kubectl create namespace k8s-homework-4-incident
namespace/k8s-homework-4-incident created
```

```text
$ kubectl -n k8s-homework-4-incident apply -f -
Warning: spec.SessionAffinity is ignored for headless services
service/calc-headless created
```

```text
$ kubectl -n k8s-homework-4-incident apply -f -
statefulset.apps/calc created
```

```text
$ kubectl -n k8s-homework-4-incident get pods,pvc
NAME         READY   STATUS    RESTARTS   AGE
pod/calc-0   0/1     Pending   0          3s

NAME                                STATUS    VOLUME   CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-calc-0   Pending                                      fast-ssd       <unset>                 3s
```

```text
$ kubectl -n k8s-homework-4-incident describe pvc data-calc-0
Name:          data-calc-0
Namespace:     k8s-homework-4-incident
StorageClass:  fast-ssd
Status:        Pending
Volume:        
Labels:        app=calc
Annotations:   <none>
Finalizers:    [kubernetes.io/pvc-protection]
Capacity:      
Access Modes:  
VolumeMode:    Filesystem
Used By:       calc-0
Events:
  Type     Reason              Age              From                         Message
  ----     ------              ----             ----                         -------
  Warning  ProvisioningFailed  1s (x2 over 3s)  persistentvolume-controller  storageclass.storage.k8s.io "fast-ssd" not found
```

```text
$ kubectl -n k8s-homework-4-incident delete statefulset calc --wait=true
statefulset.apps "calc" deleted from k8s-homework-4-incident namespace
```

```text
$ kubectl -n k8s-homework-4-incident delete pvc data-calc-0
persistentvolumeclaim "data-calc-0" deleted from k8s-homework-4-incident namespace
```

```text
$ kubectl -n k8s-homework-4-incident apply -f -
statefulset.apps/calc created
```

```text
$ kubectl -n k8s-homework-4-incident rollout status statefulset/calc --timeout=150s
Waiting for 2 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
partitioned roll out complete: 2 new pods have been updated...
```

```text
$ kubectl -n k8s-homework-4-incident get endpoints
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
NAME            ENDPOINTS   AGE
calc-headless   <none>      5s
```

```text
$ kubectl -n k8s-homework-4-incident exec calc-0 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-0","result":42.0}
```

```text
$ kubectl -n k8s-homework-4-incident exec calc-0 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-0"}
```

```text
$ kubectl -n k8s-homework-4-incident exec calc-0 -- ls -al /var/data
total 8
drwxrwxrwx 2 root root 4096 Dec 20 20:17 .
drwxr-xr-x 1 root root 4096 Dec 20 20:17 ..
```

Манифест `templates/broken/01-service.yaml`

```text
$ kubectl -n k8s-homework-4-incident apply -f -
Warning: spec.SessionAffinity is ignored for headless services
service/calc-headless configured
```

Манифест `templates/broken/02-statefulset.yaml`

```text
$ kubectl -n k8s-homework-4-incident apply -f -
statefulset.apps/calc configured
```

```text
$ kubectl -n k8s-homework-4-incident rollout status statefulset/calc --timeout=150s
Waiting for partitioned roll out to finish: 0 out of 2 new pods have been updated...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for partitioned roll out to finish: 1 out of 2 new pods have been updated...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
Waiting for 1 pods to be ready...
partitioned roll out complete: 2 new pods have been updated...
```

```text
$ kubectl -n k8s-homework-4-incident get endpoints,pvc
Warning: v1 Endpoints is deprecated in v1.33+; use discovery.k8s.io/v1 EndpointSlice
NAME                      ENDPOINTS                               AGE
endpoints/calc-headless   10.244.120.78:5000,10.244.120.98:5000   72s

NAME                                STATUS   VOLUME                                     CAPACITY   ACCESS MODES   STORAGECLASS   VOLUMEATTRIBUTESCLASS   AGE
persistentvolumeclaim/data-calc-0   Bound    pvc-fbed4e03-76a7-437a-bd5f-678192510fc9   100Mi      RWO            standard       <unset>                 69s
persistentvolumeclaim/data-calc-1   Bound    pvc-867f10ca-972a-41f3-b509-62d01b39b9d6   100Mi      RWO            standard       <unset>                 68s
```

```text
$ kubectl -n k8s-homework-4-incident exec calc-0 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/calc?op=mul&a=6&b=7', timeout=6).read().decode())
{"hostname":"calc-0","result":42.0}
```

```text
$ kubectl -n k8s-homework-4-incident exec calc-0 -- python -c import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/stats', timeout=6).read().decode())
{"count":1,"data_dir":"/data","file_exists":true,"history_file":"/data/history.log","hostname":"calc-0"}
```
