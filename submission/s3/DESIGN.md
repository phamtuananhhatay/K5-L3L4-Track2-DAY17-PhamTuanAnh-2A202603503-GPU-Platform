# S3 — Mở rộng dịch vụ phân loại ảnh kiện hàng

## 1. Ứng dụng và tải

Một request chứa một ảnh crop và parcel_id. Luồng xử lý: kiểm tra ảnh → chuẩn hóa → gom batch → ResNet-18 → lưu kết quả có model_version → trả nhãn cho bộ điều khiển phân loại. CIFAR-10 của lab là proxy kỹ thuật, chưa phải model được kiểm chứng trên ảnh kiện hàng thực tế.

Kịch bản đặt ra là mở rộng từ một trạm 50 request/s lên 100 trạm, tương ứng peak 5000 request/s. Tải peak kéo dài 4 giờ/ngày, các giờ còn lại là 500 request/s. Khi đó tải trung bình bằng (4×5000+20×500)/24 = 1250 request/s, peak/avg = 4. Đây là giả định để tính quy mô. SLO đề xuất là end-to-end p95 200 ms; bài lab chưa đo độ trễ này trên hệ thống thực.

## 2. Nút thắt và bằng chứng

S1 trên T4: inference 2658.44 ảnh/s, batch 64, p95 tính mỗi batch 14.63 ms, cold start 0.2831 s. Train nhanh hơn không trực tiếp làm tăng năng lực serving. Dùng 50% throughput S1 làm năng lực kế hoạch mỗi replica GPU: 1329.22 request/s; hệ số giảm là giả định để tránh tính trùng lợi ích chuẩn bị dữ liệu, batch và overhead dịch vụ. Phải benchmark lại sau khi tách tầng.

API có kiểm tra ảnh và tiền xử lý CPU; công suất 1000 request/s/replica là giả định, không lấy W1 làm benchmark trực tiếp cho ảnh. S2 cho thấy W1 processes tốt hơn threads, còn W3 threads/async khoảng 7.44×/7.22×; vì vậy dùng process cho CPU và async cho gọi dịch vụ/ghi kết quả. Cần đo bottleneck thực tế trước khi chọn số process trong mỗi pod.

S2 CPU policy p95 wait 127 s; queue policy 3 s trên cùng trace. Bằng chứng này hỗ trợ chọn queue age/depth cho worker IO, không chứng minh SLO 200 ms. Tín hiệu GPU còn cần request rate, concurrency và lịch peak để chuẩn bị trước tải.

## 3. Số replica, lượng việc đang xử lý và cold start

Nguồn số có thể kiểm bằng [design.yaml](design.yaml), [S1](../../results/s1.json), [S2](../../results/s2.json).

| Tầng | X request/s/replica | Util mục tiêu | Replica peak | Replica min | W trung bình giả định | L = λW |
|---|---:|---:|---:|---:|---:|---:|
| API/preprocess | 1000, giả định | 0.7 | ceil(5000/700) = 8 | 2 | 0.020 s | 100 |
| GPU | 1329.2188, suy ra 0.5×S1 | 0.7 | ceil(5000/930.4532) = 6 | 2 | 0.025 s | 125 |

Little dùng W trung bình giả định, không dùng p95 mỗi batch làm trung bình. Ngân sách tham khảo: API 20 ms + gom batch tối đa 10 ms + tính GPU và điều phối 25 ms + lưu/truyền 20 ms, còn dư cho biến động. Không cộng p95 từng tầng để khẳng định p95 end-to-end.

Headroom λ×T_cold ở peak: 5000×0.283088381 ≈ 1415.44 request GPU; API 5000×2 = 10000 request. Đây là lượng đến trong cold interval, không phải kích thước queue an toàn cho SLO 200 ms. Production còn có tải image, tải trọng số, scheduler và cấp node; nếu cold thực tế 30 s thì lượng đến là 150000 request. Do đó cần prewarm trước peak, không dựa vào queue giữ tất cả request chờ GPU lạnh.

## 4. Kiến trúc và cách tăng giảm replica

```mermaid
flowchart LR
    Camera[Camera + parcel_id] --> API[API / preprocess Deployment]
    API --> Buffer[Bounded batch queue / deadline]
    Buffer --> GPU[GPU inference Deployment]
    GPU --> Store[Versioned result store]
    Store --> Reply[Sorting decision]
    Metrics[Prometheus: rate / queue age / depth] --> KEDA[KEDA + scheduled prewarm]
    KEDA --> GPU
```

Duy trì ít nhất hai replica mỗi tầng để có dư địa availability. Trước cửa sổ peak, tăng GPU lên 6; API scale từ 2 lên 8 theo CPU, có thể đặt lịch tương ứng sau khi đo. Queue có giới hạn, request có deadline và cơ chế backpressure; chỉ lưu idempotency key/ảnh cần thiết theo chính sách dữ liệu.

KEDA tham khảo dùng rate nhận vào để scale trước queue dài, thêm queue depth và cron giờ cao điểm. Tín hiệu CPU không đủ cho GPU/IO worker. Các ngưỡng trong manifest là giá trị thiết kế, cần tuning cùng batch timeout và đo tải.

Nếu tải đột ngột tăng lên 3 lần peak, 6 GPU sẽ không đủ. Khi đó cần giới hạn request, trả retry-after hoặc chuyển kiện sang lane thủ công; SLO có thể bị vi phạm. Node pool cũng phải có đủ GPU thực để pod mới được xếp lịch. Nếu một GPU hỏng đúng giờ peak, cần node dự phòng hoặc chấp nhận giảm khả năng phục vụ.

## 5. GPU và chia sẻ

Chọn một T4 riêng cho mỗi replica do đã có số đo trực tiếp. Min 2 GPU, peak 6 GPU. Chưa chứng minh một GPU chia sẻ nhiều pod vẫn giữ cùng throughput/latency; không giả định time-slicing hoặc MPS đem lại cách ly tương đương dedicated. Không thiết kế MIG trên T4. Không có LLM nên không tính KV cache.

Namespace riêng có quota 6 GPU; chia sẻ giữa team bằng namespace/quota trước, chưa cần Kueue cho dịch vụ trực tuyến này. Nếu có batch training cạnh tranh GPU, có thể đưa job vào Kueue nhưng phải giữ capacity serving riêng. Giá trị quota không bảo đảm có đủ node hay chịu được mọi hỏng hóc.

## 6. Manifest và yêu cầu đối với server

Có bốn file trong [manifests/](manifests/): API, inference, autoscale, reliability. Đây là tài liệu cấu hình, chưa deploy; image example.invalid phải được thay bằng image thật sau khi viết server. Không có server HTTP, model registry hay broker production được cài sẵn bởi lab.

Server GPU cần có /startupz và /readyz trả 200 sau khi kiểm checksum, load weights và warmup xong. Trước đó readiness trả 503. /livez kiểm tra server còn hoạt động. Các endpoint này phải được viết trong ứng dụng, ngoài cấu hình probe YAML. Startup probe cho phép tối đa khoảng 120 s; đây là giới hạn chờ khởi tạo, khác cold start đo trong S1.

Cần Kubernetes, NVIDIA device plugin và driver, KEDA CRD/controller, Prometheus cùng metrics hợp lệ. Nhãn GPU và endpoint metrics phải được xác minh tại cluster thực. Kubernetes nhận GPU resource nguyên; probes phải do ứng dụng triển khai đúng. Nguồn: [GPU scheduling](https://kubernetes.io/docs/tasks/manage-gpus/scheduling-gpus/), [startup/readiness probes](https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/). Spec autoscale: [KEDA ScaledObject](https://keda.sh/docs/2.21/reference/scaledobject-spec/), [Prometheus scaler](https://keda.sh/docs/2.21/scalers/prometheus/).

## 7. Các tình huống hỏng và cách xử lý

| Lỗi riêng ứng dụng | Phát hiện | Phản ứng |
|---|---|---|
| Ảnh mờ/tối, không chứa kiện | Tỷ lệ ảnh bị reject và confidence theo camera | Chụp lại, chuyển kiểm tra thủ công; theo dõi thay đổi ánh sáng |
| Gom batch làm vượt deadline | Queue age, timeout và end-to-end p95 | Giảm timeout, prewarm, rate-limit và bỏ request hết hạn thay vì trả quyết định muộn |
| Load nhầm checkpoint sau rollout | Checksum/version và canary agreement, readiness | Không nhận traffic trước warmup; rollback bản đã kiểm chứng |
| Retry gây quyết định phân loại trùng | Idempotency key theo parcel_id/camera event và model_version | Trả lại kết quả đã lưu; không áp dụng hai lần hành động vật lý |

## 8. Chi phí và phương án rẻ hơn

Giá giả định 0.50 USD/GPU-giờ để minh họa, không phải báo giá nhà cung cấp. Không bao gồm CPU, RAM, mạng, broker, lưu trữ và vận hành.

- Sàn 2 GPU chạy 24 h: 48 GPU-giờ/ngày, 24 USD/ngày.
- Trần 6 GPU chạy 24 h: 144 GPU-giờ/ngày, 72 USD/ngày.
- Lịch peak 4 h×6 + 20 h×2 và prewarm thêm 5 phút cho 4 GPU: 64.3333 GPU-giờ/ngày, 32.1667 USD/ngày.
- Số request/ngày = 1250×86400 = 108000000.
- GPU-only USD/1000 request = 32.1667 / (108000000/1000) ≈ 0.0002978395.

Hai kịch bản 48 và 144 GPU-giờ là biên chạy cả ngày; số USD/1000 request trong YAML dùng lịch 64.3333 GPU-giờ gồm prewarm từ 07:55, không dùng lẫn các kịch bản. Chưa cộng phần giữ worker thêm sau peak theo stabilization; vì vậy đây là ngân sách lịch danh định, không phải hóa đơn autoscale chính xác. Tổng chi phí thực tế phải cộng các tầng khác; nếu chỉ xử lý một nửa số request mà giữ nguyên lịch GPU, GPU cost/request tăng gấp đôi.

Phương án tiết kiệm: ngoài peak giảm min từ 2 xuống 1 GPU: 4×6 + 20×1 + (5/60)×5 = 44.4167 GPU-giờ/ngày gồm prewarm, khoảng 22.2083 USD/ngày, tiết kiệm khoảng 9.96 USD/ngày trong mô hình giá này. Đổi lại mất dự phòng GPU ngoài peak và khó giữ SLO khi lỗi hoặc tải nhảy. Cần so chi phí lane thủ công và rủi ro downtime trước khi chọn.

## Giới hạn và nguồn hỗ trợ

Model và dữ liệu của lab mới giúp ước lượng hiệu năng, chưa đủ để đánh giá chất lượng phân loại kiện hàng thực. Các con số sizing phụ thuộc giả định đã nêu; chưa có phép đo end-to-end hoặc triển khai production. ChatGPT/Codex hỗ trợ xây dựng kịch bản, tính toán và soạn thiết kế; chi tiết ghi tại [báo cáo cá nhân](../../report/individual/2A202603503_PhamTuanAnh.md#5-nguồn-và-khai-báo-ai).
