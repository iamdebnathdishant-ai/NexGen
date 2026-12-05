-- =====================================================================
-- DATABASE: online_examination_system
-- NexGen – Online Examination Platform
-- Synchronized Schema for MySQL 8.0+ (Non-Destructive)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS `online_examination_system`
DEFAULT CHARACTER SET utf8mb4
DEFAULT COLLATE utf8mb4_unicode_ci;

USE `online_examination_system`;

-- =====================================================================
-- TABLE 1: users (Authentication & Role-Based Access Control)
-- Roles: 'admin', 'teacher', 'student'
-- =====================================================================
CREATE TABLE IF NOT EXISTS `users` (
    `user_id` INT NOT NULL AUTO_INCREMENT,
    `full_name` VARCHAR(100) NOT NULL,
    `username` VARCHAR(50) NOT NULL,
    `email` VARCHAR(100) NOT NULL,
    `password_hash` VARCHAR(255) NOT NULL,
    `role` ENUM('admin', 'teacher', 'student') NOT NULL,
    `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`user_id`),
    UNIQUE KEY `username` (`username`),
    UNIQUE KEY `email` (`email`),
    INDEX `idx_users_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 2: subjects (Departmental Courses & Subject Codes)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `subjects` (
    `subject_id` INT NOT NULL AUTO_INCREMENT,
    `subject_name` VARCHAR(100) NOT NULL,
    `subject_code` VARCHAR(20) NOT NULL,
    `description` TEXT DEFAULT NULL,
    `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`subject_id`),
    UNIQUE KEY `subject_code` (`subject_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 3: exams (Question Papers, Approval Workflow & Date Sheet)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `exams` (
    `exam_id` INT NOT NULL AUTO_INCREMENT,
    `exam_title` VARCHAR(150) NOT NULL,
    `subject_id` INT NOT NULL,
    `teacher_id` INT NOT NULL,
    `admin_id` INT DEFAULT NULL,
    `duration_minutes` INT NOT NULL,
    `total_marks` DECIMAL(8,2) NOT NULL,
    `start_time` DATETIME DEFAULT NULL,
    `end_time` DATETIME DEFAULT NULL,
    `status` ENUM('draft', 'pending', 'approved', 'rejected', 'completed') DEFAULT 'draft',
    `is_datesheet_published` TINYINT(1) NOT NULL DEFAULT 0,
    `instructions` TEXT DEFAULT NULL,
    `admin_feedback` TEXT DEFAULT NULL,
    `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`exam_id`),
    KEY `subject_id` (`subject_id`),
    KEY `teacher_id` (`teacher_id`),
    KEY `admin_id` (`admin_id`),
    INDEX `idx_exams_workflow` (`status`, `is_datesheet_published`),
    CONSTRAINT `exams_ibfk_1` FOREIGN KEY (`subject_id`) REFERENCES `subjects` (`subject_id`),
    CONSTRAINT `exams_ibfk_2` FOREIGN KEY (`teacher_id`) REFERENCES `users` (`user_id`),
    CONSTRAINT `exams_ibfk_3` FOREIGN KEY (`admin_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 4: questions (Multiple-Choice Question Bank per Exam)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `questions` (
    `question_id` INT NOT NULL AUTO_INCREMENT,
    `exam_id` INT NOT NULL,
    `question_text` TEXT NOT NULL,
    `marks` DECIMAL(6,2) NOT NULL DEFAULT 1.00,
    `question_type` ENUM('MCQ') DEFAULT 'MCQ',
    PRIMARY KEY (`question_id`),
    KEY `exam_id` (`exam_id`),
    CONSTRAINT `questions_ibfk_1` FOREIGN KEY (`exam_id`) REFERENCES `exams` (`exam_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 5: options (Four Options & Server-Side Correct Key)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `options` (
    `option_id` INT NOT NULL AUTO_INCREMENT,
    `question_id` INT NOT NULL,
    `option_text` TEXT NOT NULL,
    `is_correct` TINYINT(1) DEFAULT 0,
    PRIMARY KEY (`option_id`),
    KEY `question_id` (`question_id`),
    CONSTRAINT `options_ibfk_1` FOREIGN KEY (`question_id`) REFERENCES `questions` (`question_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 6: exam_attempts (Student Examination Sessions & Server Timers)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `exam_attempts` (
    `attempt_id` INT NOT NULL AUTO_INCREMENT,
    `exam_id` INT NOT NULL,
    `student_id` INT NOT NULL,
    `started_at` DATETIME DEFAULT CURRENT_TIMESTAMP,
    `submitted_at` DATETIME DEFAULT NULL,
    `status` ENUM('in_progress', 'submitted', 'auto_submitted') DEFAULT 'in_progress',
    PRIMARY KEY (`attempt_id`),
    UNIQUE KEY `exam_id` (`exam_id`, `student_id`),
    KEY `student_id` (`student_id`),
    INDEX `idx_attempts_status` (`status`, `started_at`),
    CONSTRAINT `exam_attempts_ibfk_1` FOREIGN KEY (`exam_id`) REFERENCES `exams` (`exam_id`),
    CONSTRAINT `exam_attempts_ibfk_2` FOREIGN KEY (`student_id`) REFERENCES `users` (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 7: student_answers (Auto-Saved & Evaluated Student Responses)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `student_answers` (
    `answer_id` INT NOT NULL AUTO_INCREMENT,
    `attempt_id` INT NOT NULL,
    `question_id` INT NOT NULL,
    `selected_option_id` INT DEFAULT NULL,
    `is_correct` TINYINT(1) DEFAULT 0,
    `marks_obtained` DECIMAL(6,2) DEFAULT 0.00,
    `answered_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (`answer_id`),
    UNIQUE KEY `attempt_id` (`attempt_id`, `question_id`),
    KEY `question_id` (`question_id`),
    KEY `selected_option_id` (`selected_option_id`),
    CONSTRAINT `student_answers_ibfk_1` FOREIGN KEY (`attempt_id`) REFERENCES `exam_attempts` (`attempt_id`) ON DELETE CASCADE,
    CONSTRAINT `student_answers_ibfk_2` FOREIGN KEY (`question_id`) REFERENCES `questions` (`question_id`),
    CONSTRAINT `student_answers_ibfk_3` FOREIGN KEY (`selected_option_id`) REFERENCES `options` (`option_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- TABLE 8: results (Automatically Evaluated Student Report Cards)
-- =====================================================================
CREATE TABLE IF NOT EXISTS `results` (
    `result_id` INT NOT NULL AUTO_INCREMENT,
    `attempt_id` INT NOT NULL,
    `total_marks` DECIMAL(8,2) NOT NULL,
    `obtained_marks` DECIMAL(8,2) NOT NULL DEFAULT 0.00,
    `percentage` DECIMAL(5,2) NOT NULL DEFAULT 0.00,
    `result_status` ENUM('pass', 'fail') NOT NULL,
    `generated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`result_id`),
    UNIQUE KEY `attempt_id` (`attempt_id`),
    CONSTRAINT `results_ibfk_1` FOREIGN KEY (`attempt_id`) REFERENCES `exam_attempts` (`attempt_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- =====================================================================
-- IDEMPOTENT SEED DATA (Safe for Fresh Installations)
-- Passwords are stored strictly as Werkzeug scrypt hashes.
-- =====================================================================
INSERT IGNORE INTO `users` (`user_id`, `full_name`, `username`, `email`, `password_hash`, `role`) VALUES
(1, 'System Administrator', 'admin', 'admin@example.com', 'scrypt:32768:8:1$3bnTF3Tmv9kAWVwK$ce2601faefdaaf4d7d9e6c45c6578b0e22d578df6505b5260a7d4de0377ac710b9035f88f106c0ed1c5941d8fb88de640361c8d1926b32dc5a56786cbc2ccb27', 'admin'),
(2, 'Demo Teacher', 'teacher', 'teacher@example.com', 'scrypt:32768:8:1$kF72BWoCEiTtGDGT$02227323a0c0d8e5e66bc0ffd2ff0120f27214b5e032e5b1e68188e5db09d9613f1e631b79cb47334546238a5f265587f6da2dfc08694e625b39327ddfd3fa92', 'teacher'),
(3, 'Demo Student', 'student', 'student@example.com', 'scrypt:32768:8:1$96gTvGsrttwZaiS2$b5ed4540ec49c9717b825186073f3d3d321a40f615c46799efec25b425e6e06e9a54f4fb04d64ef861d352014191b20882fdb2e13a7c870db44f15785d1073d3', 'student');

INSERT IGNORE INTO `subjects` (`subject_id`, `subject_name`, `subject_code`, `description`) VALUES
(1, 'Database Management System', 'DBMS101', 'Database concepts and SQL'),
(2, 'Computer Programming', 'CSE101', 'Programming fundamentals'),
(3, 'Operating System', 'OS101', 'Operating system concepts'),
(4, 'Computer Networks', 'CN101', 'Networking fundamentals'),
(5, 'Web Technology', 'WT101', 'HTML, CSS and JavaScript');
