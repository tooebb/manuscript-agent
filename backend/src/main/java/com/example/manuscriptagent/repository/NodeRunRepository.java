package com.example.manuscriptagent.repository;

import com.example.manuscriptagent.entity.NodeRun;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface NodeRunRepository extends JpaRepository<NodeRun, Long> {

    List<NodeRun> findByJobIdOrderByNodeOrderAsc(String jobId);

    Optional<NodeRun> findByJobIdAndNodeName(String jobId, String nodeName);
}
