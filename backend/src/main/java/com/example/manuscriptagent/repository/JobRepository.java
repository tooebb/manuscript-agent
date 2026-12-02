package com.example.manuscriptagent.repository;

import com.example.manuscriptagent.entity.Job;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface JobRepository extends JpaRepository<Job, String> {

    List<Job> findAllByOrderByCreatedAtDesc();
}
