# Local readiness
Observed December 10 in Windows PowerShell 7.6.9. The new workspace contained empty outputs and work directories. No PayProof-named directory or filename was found in the accessible Documents/Codex tree.

Windows 11 Home Single Language, NT build 26300. AMD Ryzen 7 7435HS, 8 cores and 16 logical processors. Windows reported 23.69 GiB usable RAM, 8.43 GiB free at inspection, about 180.5 GiB free on C:, and an NVIDIA GeForce RTX 4050 Laptop GPU. A single app process and one browser worker fit this machine. OCR does not need the GPU.

Node 24.18.1, npm 11.16.0, pnpm 11.25.0, Git 2.55.0.windows.3, uv 0.13.6 and Docker CLI 29.9.3 were present. The Docker engine pipe was unavailable. Default python is MSYS2 Python 3.14.6. Native Windows Python 3.14.0 also exists under LocalAppData. The py launcher listed no installations. Prefer an explicit native interpreter and project venv. pip and winget are present. AWS CLI, SAM, CDK and Tesseract executables were absent from PATH. There were no matching AWS/GitHub/OpenAI environment-variable names in the inspection shell. No credential files were read.

A local build needs a Python environment, open-source dependencies and synthetic samples. It needs no AWS, GitHub, paid API or institution account. Proposed cloud resources, authorizations and pricing are described in docs/CLOUD.md. Credentials should stay in local profiles or instance roles. An approved institutional contact and permission to use notices would be prerequisites for a real pilot. The demo uses fictional branding and the requested navy/emerald palette.
