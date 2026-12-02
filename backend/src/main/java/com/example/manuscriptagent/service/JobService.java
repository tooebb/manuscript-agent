package com.example.manuscriptagent.service;

import com.example.manuscriptagent.entity.Job;
import com.example.manuscriptagent.entity.NodeRun;
import com.example.manuscriptagent.repository.JobRepository;
import com.example.manuscriptagent.repository.NodeRunRepository;
import jakarta.annotation.PreDestroy;
import java.io.BufferedReader;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;

@Service
public class JobService {

    private static final List<String> NODE_NAMES =
            List.of("parse", "chunk", "extract", "validate", "proofread", "to_xml");

    private final JobRepository jobRepository;
    private final NodeRunRepository nodeRunRepository;
    private final ExecutorService executor = Executors.newFixedThreadPool(2);

    @Value("${app.home:..}")
    private String appHome;

    @Value("${app.data-dir:./data}")
    private String dataDir;

    @Value("${agent.python:}")
    private String pythonOverride;

    @Value("${agent.timeout-seconds:180}")
    private int timeoutSeconds;

    @Value("${agent.mock-file:}")
    private String mockFile;

    private Path cachedProjectHome;

    public JobService(JobRepository jobRepository, NodeRunRepository nodeRunRepository) {
        this.jobRepository = jobRepository;
        this.nodeRunRepository = nodeRunRepository;
    }

    @PreDestroy
    public void shutdown() {
        executor.shutdownNow();
    }

    public Map<String, Object> createJob(MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new IllegalArgumentException("请选择要上传的 .docx 文件");
        }
        String original = file.getOriginalFilename() == null ? "manuscript.docx" : file.getOriginalFilename();
        if (!original.toLowerCase(Locale.ROOT).endsWith(".docx")) {
            throw new IllegalArgumentException("只支持 .docx 文件");
        }

        String id = UUID.randomUUID().toString();
        Path work = Paths.get(dataDir, "jobs", id).toAbsolutePath().normalize();
        try {
            Files.createDirectories(work);
            file.transferTo(work.resolve("input.docx").toFile());
        } catch (IOException exception) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "保存上传文件失败");
        }

        long now = System.currentTimeMillis();
        Job job = new Job();
        job.setId(id);
        job.setOriginalFilename(original);
        job.setStatus("QUEUED");
        job.setCreatedAt(now);
        job.setUpdatedAt(now);
        job.setWorkDir(work.toString());
        jobRepository.save(job);

        for (int index = 0; index < NODE_NAMES.size(); index++) {
            NodeRun node = new NodeRun();
            node.setJobId(id);
            node.setNodeName(NODE_NAMES.get(index));
            node.setNodeOrder(index);
            node.setStatus("PENDING");
            nodeRunRepository.save(node);
        }

        executor.submit(() -> runJob(id));
        return summary(job);
    }

    public List<Map<String, Object>> listSummaries() {
        return jobRepository.findAllByOrderByCreatedAtDesc().stream()
                .map(this::summary)
                .toList();
    }

    public Map<String, Object> detail(String id) {
        Job job = getJob(id);
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("job", job);
        body.put("nodes", nodeRunRepository.findByJobIdOrderByNodeOrderAsc(id));
        body.put("result", readIfExists(job.getResultPath()));
        body.put("issues", readIfExists(job.getIssuesPath()));
        return body;
    }

    public Map<String, Object> confirm(String id) {
        Job job = getJob(id);
        if (!"SUCCEEDED".equals(job.getStatus()) && !"REVIEWED".equals(job.getStatus())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "任务尚未完成，不能复核");
        }
        job.setStatus("REVIEWED");
        job.setUpdatedAt(System.currentTimeMillis());
        jobRepository.save(job);
        return summary(job);
    }

    public String fileContent(String id, String type) {
        Job job = getJob(id);
        String path = switch (type) {
            case "result" -> job.getResultPath();
            case "issues" -> job.getIssuesPath();
            case "xml" -> job.getXmlPath();
            default -> throw new IllegalArgumentException("未知文件类型：" + type);
        };
        if (path == null || path.isBlank()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "文件尚未生成");
        }
        Path file = Paths.get(path);
        if (!Files.exists(file)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "文件不存在");
        }
        try {
            return Files.readString(file, StandardCharsets.UTF_8);
        } catch (IOException exception) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "读取文件失败");
        }
    }

    public String logContent(String id, String node) {
        Job job = getJob(id);
        Path log = Paths.get(job.getWorkDir()).resolve(node + ".log");
        if (!Files.exists(log)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "日志不存在");
        }
        try {
            return Files.readString(log, StandardCharsets.UTF_8);
        } catch (IOException exception) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "读取日志失败");
        }
    }

    private void runJob(String jobId) {
        try {
            doRunJob(jobId);
        } catch (Exception exception) {
            jobRepository.findById(jobId).ifPresent(job -> {
                job.setStatus("FAILED");
                job.setErrorMessage("工作流异常：" + exception.getClass().getSimpleName() + ": " + exception.getMessage());
                job.setUpdatedAt(System.currentTimeMillis());
                jobRepository.save(job);
            });
        }
    }

    private void doRunJob(String jobId) {
        Job job = getJob(jobId);
        job.setStatus("RUNNING");
        job.setUpdatedAt(System.currentTimeMillis());
        jobRepository.save(job);

        Path work = Paths.get(job.getWorkDir());
        List<String> extractArgs = new ArrayList<>(List.of(
                "--input", work.resolve("chunks.json").toString(),
                "--output", work.resolve("extracted.json").toString()));
        if (mockFile != null && !mockFile.isBlank()) {
            extractArgs.add("--mock-file");
            extractArgs.add(resolveMockFile());
        }
        List<Step> steps = List.of(
                new Step("parse", List.of(
                        "--input", work.resolve("input.docx").toString(),
                        "--output", work.resolve("parsed.json").toString())),
                new Step("chunk", List.of(
                        "--input", work.resolve("parsed.json").toString(),
                        "--output", work.resolve("chunks.json").toString())),
                new Step("extract", extractArgs),
                new Step("validate", List.of(
                        "--input", work.resolve("extracted.json").toString(),
                        "--output", work.resolve("validated.json").toString(),
                        "--parsed", work.resolve("parsed.json").toString())),
                new Step("proofread", List.of(
                        "--input", work.resolve("validated.json").toString(),
                        "--output", work.resolve("issues.json").toString(),
                        "--parsed", work.resolve("parsed.json").toString())),
                new Step("to_xml", List.of(
                        "--input", work.resolve("validated.json").toString(),
                        "--output", work.resolve("article.xml").toString()))
        );

        for (Step step : steps) {
            NodeRun node = nodeRunRepository.findByJobIdAndNodeName(jobId, step.name())
                    .orElseThrow(() -> new IllegalStateException("节点不存在：" + step.name()));
            long started = System.currentTimeMillis();
            node.setStatus("RUNNING");
            node.setStartedAt(started);
            node.setFinishedAt(0);
            node.setDurationMs(0);
            node.setErrorMessage(null);
            nodeRunRepository.save(node);

            ProcessResult result = runPython(step.name(), step.args(), work);
            long finished = System.currentTimeMillis();
            node.setFinishedAt(finished);
            node.setDurationMs(finished - started);
            node.setMetaJson(readIfExists(work.resolve(step.name() + ".meta.json")));

            if (result.exitCode() != 0) {
                String error = result.tail() == null || result.tail().isBlank()
                        ? "exit code " + result.exitCode()
                        : result.tail();
                node.setStatus("FAILED");
                node.setErrorMessage(error);
                nodeRunRepository.save(node);
                job.setStatus("FAILED");
                job.setErrorMessage("节点 " + step.name() + " 失败：" + error);
                job.setUpdatedAt(finished);
                jobRepository.save(job);
                return;
            }

            node.setStatus("SUCCEEDED");
            nodeRunRepository.save(node);
        }

        job.setStatus("SUCCEEDED");
        job.setResultPath(work.resolve("validated.json").toString());
        job.setIssuesPath(work.resolve("issues.json").toString());
        job.setXmlPath(work.resolve("article.xml").toString());
        job.setUpdatedAt(System.currentTimeMillis());
        jobRepository.save(job);
    }

    private ProcessResult runPython(String stepName, List<String> args, Path work) {
        List<String> command = new ArrayList<>();
        command.add(resolvePython());
        command.add("-X");
        command.add("utf8");
        command.add("-m");
        command.add("manuscript_agent");
        command.add("--step");
        command.add(stepName);
        command.addAll(args);

        Path log = work.resolve(stepName + ".log");
        ProcessBuilder builder = new ProcessBuilder(command);
        builder.directory(projectHome().toFile());
        builder.redirectErrorStream(true);
        builder.redirectOutput(log.toFile());

        Map<String, String> environment = builder.environment();
        environment.put("PYTHONIOENCODING", "utf-8");
        environment.put("PYTHONUTF8", "1");
        environment.put("PYTHONPATH", projectHome().resolve("agent").toString());
        loadDotEnv().forEach(environment::putIfAbsent);

        try {
            Process process = builder.start();
            boolean finished = process.waitFor(timeoutSeconds, TimeUnit.SECONDS);
            if (!finished) {
                process.destroyForcibly();
                return new ProcessResult(124, "step timed out after " + timeoutSeconds + "s");
            }
            return new ProcessResult(process.exitValue(), tail(log, 6000));
        } catch (IOException exception) {
            return new ProcessResult(1, "failed to start python: " + exception.getMessage());
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            return new ProcessResult(1, "interrupted");
        }
    }

    private String resolveMockFile() {
        Path path = Paths.get(mockFile);
        return path.isAbsolute() ? path.toString() : projectHome().resolve(path).normalize().toString();
    }

    private String resolvePython() {
        if (pythonOverride != null && !pythonOverride.isBlank()) {
            return pythonOverride;
        }
        Path windows = projectHome().resolve(".venv").resolve("Scripts").resolve("python.exe");
        if (Files.exists(windows)) {
            return windows.toString();
        }
        Path unix = projectHome().resolve(".venv").resolve("bin").resolve("python");
        if (Files.exists(unix)) {
            return unix.toString();
        }
        return "python";
    }

    private Path projectHome() {
        if (cachedProjectHome != null) {
            return cachedProjectHome;
        }
        Path cwd = Paths.get("").toAbsolutePath().normalize();
        List<Path> candidates = new ArrayList<>();
        candidates.add(cwd);
        candidates.add(Paths.get(appHome).toAbsolutePath().normalize());
        if (cwd.getParent() != null) {
            candidates.add(cwd.getParent());
        }
        for (Path candidate : candidates) {
            if (Files.exists(candidate.resolve("agent"))) {
                cachedProjectHome = candidate;
                return cachedProjectHome;
            }
        }
        cachedProjectHome = cwd;
        return cachedProjectHome;
    }

    private Map<String, String> loadDotEnv() {
        Map<String, String> values = new HashMap<>();
        Path envFile = projectHome().resolve(".env");
        if (!Files.exists(envFile)) {
            return values;
        }
        try (BufferedReader reader = Files.newBufferedReader(envFile, StandardCharsets.UTF_8)) {
            String line;
            while ((line = reader.readLine()) != null) {
                line = line.trim();
                if (line.isEmpty() || line.startsWith("#")) {
                    continue;
                }
                int separator = line.indexOf('=');
                if (separator <= 0) {
                    continue;
                }
                String key = line.substring(0, separator).trim();
                String value = line.substring(separator + 1).trim();
                if (value.length() >= 2) {
                    char first = value.charAt(0);
                    char last = value.charAt(value.length() - 1);
                    if ((first == '"' && last == '"') || (first == '\'' && last == '\'')) {
                        value = value.substring(1, value.length() - 1);
                    }
                }
                values.put(key, value);
            }
        } catch (IOException ignored) {
            // .env 读取失败不阻塞任务；Python 侧会给出更明确的错误。
        }
        return values;
    }

    private Job getJob(String id) {
        return jobRepository.findById(id)
                .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "任务不存在：" + id));
    }

    private Map<String, Object> summary(Job job) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("id", job.getId());
        body.put("originalFilename", job.getOriginalFilename());
        body.put("status", job.getStatus());
        body.put("createdAt", job.getCreatedAt());
        body.put("updatedAt", job.getUpdatedAt());
        body.put("errorMessage", job.getErrorMessage());
        return body;
    }

    private String readIfExists(String path) {
        if (path == null || path.isBlank()) {
            return null;
        }
        return readIfExists(Paths.get(path));
    }

    private String readIfExists(Path path) {
        if (path == null || !Files.exists(path)) {
            return null;
        }
        try {
            return Files.readString(path, StandardCharsets.UTF_8);
        } catch (IOException exception) {
            return null;
        }
    }

    private String tail(Path path, int maxChars) {
        try {
            String text = Files.readString(path, StandardCharsets.UTF_8);
            if (text.length() <= maxChars) {
                return text;
            }
            return text.substring(text.length() - maxChars);
        } catch (IOException exception) {
            return "";
        }
    }

    private record Step(String name, List<String> args) {
    }

    private record ProcessResult(int exitCode, String tail) {
    }
}
