# Local hardware plan: transcoding 1.7 million iSyntax files to DICOM in 30 days (2026-11-30)

Companion to [SIMD_and_Cloud_Estimates_Claude.md](SIMD_and_Cloud_Estimates_Claude.md) and [DpsBulk_Collection_Claude.md](DpsBulk_Collection_Claude.md). Tags: **[verified]** (measured here), **[hypothesis]** (estimate or guess). **Everything below is [hypothesis]**: prices are typical 2026 list prices from memory, not quotes (about +-30 %), and the per-core rate is unmeasured on the target CPU.

## 1. Assumptions

- Input is on a local Isilon (Dell PowerScale). Output is staged locally, then sent by DICOM C-STORE to a PACS VNA.
- 1.7 M files with the DpsBulk statistics: mean 1.48 GB (the real mean of the new files is unknown), output 2.2 x input (2.0 to 2.3 measured on the batch), 6 DICOM instances (layers) per slide.
- CPU cost 1.2 vCPU-s/MB (range 1.0 to 1.5), the guess from the AWS document, for a Zen 4 core.

## 2. Workload

| Quantity | Value |
|---|---|
| Input | about 2.5 PB |
| DICOM output | about 5.5 PB (5.0 to 5.8), about 10 M instances |
| CPU | about 840,000 core-hours (700,000 to 1,050,000) |
| Sustained read from Isilon, 30 days | about 1.0 GB/s |
| Sustained write and C-STORE, 30 days | about 2.1 GB/s (17 Gbit/s), about 183 TB and 340,000 instances per day |

30 days at 100 % utilisation needs about 1,170 cores; plan for 85 % because about 4 % of files failed on edge cases in the first batch (17 of 400) and need reruns.

## 3. Proposal

**Compute:** 10 servers, each dual AMD EPYC 9654 (2 x 96 Zen 4 cores), 384 GB RAM, 2 TB NVMe scratch, 25 GbE: 1,920 physical cores (about 1,920 c7a vCPUs). Run several processes of at most 16 threads per server, one file each (serial parts per file make larger thread counts wasteful). A process peaks at 1.4 GB.

| Case | Days |
|---|---|
| 1.2 s/MB, 100 % busy | 18 |
| 1.2 s/MB, 85 % busy | 21 |
| 1.5 s/MB, 85 % busy | 27 |
| 1.5 s/MB with SMT or the scheduling fix | under 22 |

Alternative: 5 to 6 servers with dual EPYC 9965 (2 x 192 Zen 5c); not measured, count cores only.

**Input:** read directly from Isilon, no copy. NFS with `nconnect` and large `rsize`; spread the SmartConnect pool across nodes; check the access pattern setting (streaming vs concurrency) on the directory; test first if files are on an archive tier; throttle the number of concurrent files and agree the load window with the storage team. The old Box link ran at 100 MB/s; Isilon should reach 1 GB/s (unmeasured).

**Staging:** one 90-bay chassis with 90 x 24 TB, about 1.3 to 1.6 PB usable (8+2 erasure coding), or an Isilon scratch directory. It is a buffer: 183 TB per day of lead, so 7 days is about 1.3 PB. Write under a temporary name, rename on completion, delete only after the VNA acknowledges (Storage Commitment if supported); keep the output name tied to the source name so reruns are idempotent.

**Senders:** 2 servers (16 to 32 cores, 2 x 25 GbE), many parallel associations (32 to 64; DCMTK `storescu` is one association per process, `--max-pdu 131072`), at least 2 x 25 GbE towards the VNA.

**Network:** 25 GbE per transcoder, 2 x 48-port 25 GbE switches with 100 GbE uplinks.

## 4. The VNA caps the project

The 30-day limit depends on the VNA's sustained ingest, not on transcoding. At 500 MB/s the C-STORE phase alone takes about 127 days. The VNA also needs 5.5 PB (about 11 PB raw with two copies). **Ask the VNA team for sustained ingest (MB/s, instances/s) and capacity.** If ingest is below 2 GB/s the compute fleet can shrink to match.

Check on one real slide first:
1. **Instance size:** inputs above about 4.3 GB give layer-0 files over 4 GiB (input maximum 6.77 GB, p95 3.27 GB); many VNAs and libraries fail above 2 or 4 GiB.
2. **SOP class and transfer syntax:** VL Whole Slide Microscopy (1.2.840.10008.5.1.4.1.1.77.1.6), JPEG 2000 Lossless (1.2.840.10008.1.2.4.90), YBR_RCT, Extended Offset Table accepted?
3. **Validation:** the batch output has not been checked with dciodvfy or wsidicom; slide orientation and the other metadata items are still open.
4. **Series:** six instances per series, shared frame of reference.
5. **Throughput per association:** send the six existing DICOM files of `1.isyntax` to a test node and measure MB/s.

## 5. Cost

| Item | Spec | Unit | Qty | Total (range) |
|---|---|---|---|---|
| Transcode servers | dual EPYC 9654, 384 GB, 2 TB NVMe, 25 GbE | about $30k | 10 | $300k ($250k to $400k) |
| Staging array | 90-bay JBOD, 90 x 24 TB (about $450 each), head server | about $90k | 1 | $90k ($70k to $130k) |
| Sender servers | 16 to 32 cores, 2 x 25 GbE | about $8k | 2 | $16k |
| Network | 2 x 48-port 25 GbE, 100 GbE uplinks, optics, cabling | | | $50k ($30k to $80k) |
| Racks, PDUs | | | | $15k |
| **Total** | | | | **about $470k ($380k to $650k)** |

- 3-year hardware support: 15 to 20 %, about $70k to $95k (optional). DDR5 is the most volatile line.
- 6-server variant: about $350k total; meets 30 days only with the software gains in section 7, with almost no margin.
- Running cost: about 12 kW, about 8.6 MWh in 30 days (PUE 1.5, $0.12/kWh): about $1.5k. Staff time and the reruns of about 4 % failures (about 68,000 files) are not included.
- Per slide: about $0.28 (purchase). AWS compute alone: about $0.025 on-demand ($43k), about $17k on spot; but uploading 2.5 PB and egressing 5.5 PB at about $0.09/GB is about $500k. Buying wins mainly on data movement, and only if the hardware is reused; as a free-data-movement one-off, cloud compute is about 10 x cheaper. Cheaper alternatives to price: rent 10 bare-metal or colocated servers for 2 months, or use spare cluster capacity.
- **Excluded, possibly larger:** VNA storage (about 11 PB raw at $25 to $40/TB raw, about $300k to $450k, plus licensing for 10 M instances) and any Isilon chargeback.

## 6. What moves the number most

1. Measured speed: 1.0 s/MB needs about 8 servers (-$60k); 1.5 s/MB needs about 12 (+$60k).
2. Software gain (section 7).
3. VNA ingest rate.

## 7. The 1.8 x software gain

It is the product of three guesses (1.25 x 1.3 x 1.1) from section 3 of the SIMD document, not a measurement; only the recompile test there was measured (no gain). The effort figures below are my guesses, not from earlier work:

| Part | Gain | Effort guess |
|---|---|---|
| Keep cores busy (overlap output writes, two files at once) | 1.3 x | days |
| Hand-written AVX2 kernels | 1.25 x | 3 to 6 weeks, plus bit-exactness checks |
| Tier-1 tuning in OpenJPEG | 1.1 x | open-ended ("large engineering effort") |

The first two together are about two engineer-months and give about 1.6 x, which turns 10 servers into about 7 (saves about $90k). The full 1.8 x would save about $120k to $130k, but needs the Tier-1 work. Do the scheduling fix first and measure it; the AVX2 kernels are roughly break-even (about $60k of servers against a month or more of engineering, plus a risk of subtle pixel differences).

## 8. Before buying

1. Time one transcode (input on Isilon, output on local NVMe) on one EPYC 9654 server, or a c7a.16xlarge for about $3, to replace the 1.2 s/MB guess.
2. Ask the Isilon admins for node types, tier, load and any chargeback.
3. Sample about 200 of the 1.7 M files for mean size, output ratio and failure rate (a 2 GB mean moves CPU and storage by about 35 %).
4. Get the VNA's ingest rate, capacity and instance size limit (section 4).
