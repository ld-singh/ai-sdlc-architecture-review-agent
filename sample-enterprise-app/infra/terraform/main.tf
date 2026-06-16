# Terraform infrastructure for the sample enterprise app.
# Baseline: a primary datastore and the compute that runs the services.
# There is no message broker in the baseline. Introducing one is a tracked
# architectural change that requires an ADR.

terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

provider "aws" {
  region = var.region
}

resource "aws_db_instance" "primary" {
  identifier        = "${var.environment}-orders-db"
  engine            = "postgres"
  instance_class    = var.db_instance_class
  allocated_storage = 20
  storage_encrypted = true
  multi_az          = var.environment == "prod"
  skip_final_snapshot = var.environment != "prod"
}

# Placeholder for future event infrastructure. A broker, queue or topic would be
# declared here, with least-privilege IAM and encryption, once approved by ADR.
# resource "aws_sqs_queue" "order_created" {
#   name                       = "${var.environment}-order-created"
#   visibility_timeout_seconds = 60
#   message_retention_seconds  = 1209600
#   redrive_policy = jsonencode({
#     deadLetterTargetArn = aws_sqs_queue.order_created_dlq.arn
#     maxReceiveCount     = 5
#   })
# }
