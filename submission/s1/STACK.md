# S1 — Môi trường chạy GPU

## Thông tin từ phép kiểm tra

Nguồn: [results/env.json](../../results/env.json). Môi trường đo S1: Google Colab.

| Thành phần | Giá trị ghi trong kết quả |
|---|---|
| GPU | Tesla T4 |
| Bộ nhớ GPU theo nvidia-smi | 15360 MiB |
| Compute capability | 7.5 |
| NVIDIA driver | 580.82.07 |
| CUDA của bản PyTorch | 13.0 |
| PyTorch | 2.14.1+cu130 |
| cuDNN (giá trị thô) | 92800 |
| Python | 3.13.16 |
| Hệ điều hành | Linux 6.6.159+ |
| Số CPU logic | 2 |
| PyTorch nhận CUDA | true |

## Các tầng trong môi trường

Pipeline sử dụng các tầng: GPU → NVIDIA driver → CUDA runtime/cuDNN → PyTorch → ResNet-18.

GPU Tesla T4 thực hiện các phép tính song song của mạng nơ-ron. NVIDIA driver là tầng phần mềm cho phép hệ điều hành và phần mềm CUDA sử dụng GPU. CUDA runtime cung cấp cơ chế chạy kernel và truyền dữ liệu; cuDNN cung cấp các phép toán tối ưu cho deep learning. PyTorch cung cấp tensor, autograd và optimizer để code Python xây dựng và huấn luyện model.

Trong pipeline này, CPU đọc ảnh và tiền xử lý qua Dataset/DataLoader, sau đó tensor được chuyển sang GPU. Model ResNet-18 thực hiện forward, tính loss và backward; optimizer cập nhật trọng số. Khi inference, model tạo logits và lớp dự đoán. Code có thể đọc tại [pipeline.py](../../lab/s1/pipeline.py).

Kết quả [kiểm tra môi trường](../../results/env.json) ghi cuda_available = true, GPU là Tesla T4 và torch_cuda = 13.0. Sau đó [baseline](../../results/s1/bench_baseline.json) chạy được cả train và inference trên cuda, với valid_device = true.

CUDA Version hiển thị bởi nvidia-smi phản ánh khả năng hỗ trợ CUDA của driver; torch_cuda phản ánh phiên bản CUDA dùng để build PyTorch. Không suy ra đã cài CUDA Toolkit đầy đủ chỉ từ hai giá trị này. Xem [giải thích tương thích CUDA của NVIDIA](https://docs.nvidia.com/deploy/cuda-compatibility/latest/why-cuda-compatibility.html).

## Tương thích driver và kiến trúc GPU

1. Nếu wheel PyTorch dùng CUDA mới hơn mức driver hỗ trợ thì có thể gặp lỗi gì? Lỗi nằm ở tầng nào và cần kiểm tra gì?

   Nếu driver thực sự không đáp ứng yêu cầu của CUDA runtime, việc khởi tạo CUDA hoặc chạy kernel có thể thất bại. Thông báo cụ thể tùy phiên bản, chẳng hạn cudaErrorInsufficientDriver hoặc cudaErrorCallRequiresNewerDriver. Đây là vấn đề tương thích runtime–driver, không phải lỗi kiến trúc ResNet-18. Cần kiểm tra driver qua nvidia-smi, CUDA của wheel qua torch.version.cuda và bảng tương thích; xử lý bằng driver phù hợp hoặc wheel phù hợp hơn.

   Không phải mọi runtime mới hơn driver đều lỗi: NVIDIA có minor-version compatibility với giới hạn. Vì vậy phải kiểm tra yêu cầu chính xác. Nguồn: [NVIDIA — Minor Version Compatibility](https://docs.nvidia.com/deploy/cuda-compatibility/latest/minor-version-compatibility.html).

2. Nếu image chỉ build cho sm_90 chạy trên GPU Tesla T4 của phép đo này thì sao? Nêu giả định về mã GPU/PTX có trong image.

   T4 trong phép đo có compute capability 7.5. Nếu image chỉ chứa cubin cho sm_90, không có mã GPU hoặc PTX phù hợp T4, kernel không chạy được; lỗi thường gặp là no kernel image is available for execution on the device. Container có thể khởi động nhưng lỗi khi gọi kernel.

   Cần build có target sm_75 hoặc mã tương thích T4 bằng toolchain hỗ trợ. PTX chỉ target compute_90 không giúp chạy ngược trên T4. Nếu image có thêm mã tương thích T4 thì giả định “chỉ build sm_90” không còn đúng. Nguồn: [NVIDIA — Turing Compatibility Guide](https://docs.nvidia.com/cuda/turing-compatibility-guide/).

## Công cụ hỗ trợ

ChatGPT/Codex hỗ trợ đọc thông số và giải thích các vấn đề tương thích. Phạm vi hỗ trợ được ghi trong [báo cáo cá nhân](../../report/individual/2A202603503_PhamTuanAnh.md#5-nguồn-và-khai-báo-ai).
