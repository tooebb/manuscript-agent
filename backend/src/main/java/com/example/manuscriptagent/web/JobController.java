package com.example.manuscriptagent.web;

import com.example.manuscriptagent.service.JobService;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/jobs")
public class JobController {

    private final JobService jobService;

    public JobController(JobService jobService) {
        this.jobService = jobService;
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public Map<String, Object> create(@RequestParam("file") MultipartFile file) {
        return jobService.createJob(file);
    }

    @GetMapping
    public List<Map<String, Object>> list() {
        return jobService.listSummaries();
    }

    @GetMapping("/{id}")
    public Map<String, Object> detail(@PathVariable String id) {
        return jobService.detail(id);
    }

    @GetMapping(value = "/{id}/result", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> result(@PathVariable String id) {
        return textResponse(jobService.fileContent(id, "result"), MediaType.APPLICATION_JSON);
    }

    @GetMapping(value = "/{id}/issues", produces = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<String> issues(@PathVariable String id) {
        return textResponse(jobService.fileContent(id, "issues"), MediaType.APPLICATION_JSON);
    }

    @GetMapping(value = "/{id}/xml", produces = MediaType.APPLICATION_XML_VALUE)
    public ResponseEntity<String> xml(@PathVariable String id) {
        return textResponse(jobService.fileContent(id, "xml"), MediaType.APPLICATION_XML);
    }

    @GetMapping(value = "/{id}/logs/{node}", produces = MediaType.TEXT_PLAIN_VALUE)
    public ResponseEntity<String> log(@PathVariable String id, @PathVariable String node) {
        return textResponse(jobService.logContent(id, node), MediaType.TEXT_PLAIN);
    }

    @PostMapping("/{id}/confirm")
    public Map<String, Object> confirm(@PathVariable String id) {
        return jobService.confirm(id);
    }

    private ResponseEntity<String> textResponse(String body, MediaType type) {
        return ResponseEntity.ok()
                .contentType(new MediaType(type, StandardCharsets.UTF_8))
                .body(body);
    }
}
