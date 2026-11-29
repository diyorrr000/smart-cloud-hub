# Smart Cloud Hub — AWS infratuzilmasi (Infrastructure as Code)
# EC2 (API konteyneri) + S3 (fayllar) + RDS PostgreSQL + IAM roli + CloudWatch alarm
terraform {
  required_providers {
    aws    = { source = "hashicorp/aws", version = "~> 5.0" }
    random = { source = "hashicorp/random", version = "~> 3.6" }
  }
}

provider "aws" {
  region = var.region
}

variable "region" { default = "us-east-1" }
variable "db_password" { sensitive = true }
variable "api_key" { sensitive = true }
variable "repo_url" { default = "https://github.com/<github-login>/smart-cloud-hub.git" }
variable "my_ip_cidr" { description = "SSH uchun o'z IP manzilingiz, masalan 1.2.3.4/32" }

data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

resource "random_id" "suffix" { byte_length = 4 }

# ---------- S3: fayllar uchun obyektli saqlash ----------
resource "aws_s3_bucket" "files" {
  bucket = "smart-cloud-hub-${random_id.suffix.hex}"
}

resource "aws_s3_bucket_public_access_block" "files" {
  bucket                  = aws_s3_bucket.files.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "files" {
  bucket = aws_s3_bucket.files.id
  rule {
    apply_server_side_encryption_by_default { sse_algorithm = "AES256" }
  }
}

# ---------- Xavfsizlik guruhlari ----------
resource "aws_security_group" "api" {
  name = "hub-api-sg"
  ingress {
    from_port   = 8000
    to_port     = 8000
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
  ingress {
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = [var.my_ip_cidr]
  }
  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "db" {
  name = "hub-db-sg"
  ingress {
    from_port       = 5432
    to_port         = 5432
    protocol        = "tcp"
    security_groups = [aws_security_group.api.id]
  }
}

# ---------- RDS PostgreSQL ----------
resource "aws_db_instance" "hub" {
  identifier             = "smart-cloud-hub-db"
  engine                 = "postgres"
  instance_class         = "db.t4g.micro"
  allocated_storage      = 20
  db_name                = "hub"
  username               = "hub"
  password               = var.db_password
  vpc_security_group_ids = [aws_security_group.db.id]
  skip_final_snapshot    = true
  backup_retention_period = 7
}

# ---------- IAM: EC2 faqat o'z bucketiga kira oladi (least privilege) ----------
resource "aws_iam_role" "api" {
  name = "hub-api-role"
  assume_role_policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Effect = "Allow", Principal = { Service = "ec2.amazonaws.com" }, Action = "sts:AssumeRole" }]
  })
}

resource "aws_iam_role_policy" "s3" {
  role = aws_iam_role.api.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      { Effect = "Allow", Action = ["s3:ListAllMyBuckets"], Resource = "*" },
      { Effect = "Allow", Action = ["s3:ListBucket"], Resource = aws_s3_bucket.files.arn },
      { Effect = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"], Resource = "${aws_s3_bucket.files.arn}/*" }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "cw" {
  role       = aws_iam_role.api.name
  policy_arn = "arn:aws:iam::aws:policy/CloudWatchAgentServerPolicy"
}

resource "aws_iam_instance_profile" "api" {
  name = "hub-api-profile"
  role = aws_iam_role.api.name
}

# ---------- EC2: API konteyneri ----------
resource "aws_instance" "api" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = "t3.micro"
  iam_instance_profile   = aws_iam_instance_profile.api.name
  vpc_security_group_ids = [aws_security_group.api.id]
  user_data = <<-EOF
    #!/bin/bash
    dnf install -y docker git
    systemctl enable --now docker
    git clone ${var.repo_url} /opt/hub && cd /opt/hub
    docker build -t smart-cloud-hub .
    docker run -d --restart unless-stopped -p 8000:8000 \
      -e DATABASE_URL="postgresql+psycopg://hub:${var.db_password}@${aws_db_instance.hub.address}:5432/hub" \
      -e S3_BUCKET="${aws_s3_bucket.files.bucket}" -e AWS_REGION="${var.region}" \
      -e API_KEY="${var.api_key}" smart-cloud-hub
  EOF
  tags = { Name = "smart-cloud-hub-api" }
}

# ---------- CloudWatch: CPU yuqori bo'lsa ogohlantirish ----------
resource "aws_cloudwatch_metric_alarm" "cpu" {
  alarm_name          = "hub-api-high-cpu"
  namespace           = "AWS/EC2"
  metric_name         = "CPUUtilization"
  statistic           = "Average"
  period              = 300
  evaluation_periods  = 2
  threshold           = 80
  comparison_operator = "GreaterThanThreshold"
  dimensions          = { InstanceId = aws_instance.api.id }
}

output "api_url" { value = "http://${aws_instance.api.public_dns}:8000/docs" }
output "bucket" { value = aws_s3_bucket.files.bucket }
output "db_endpoint" { value = aws_db_instance.hub.address }
