$alb    = aws elbv2 describe-load-balancers --names foodzone-alb --query "LoadBalancers[0].LoadBalancerArn" --output text
$albDns = aws elbv2 describe-load-balancers --names foodzone-alb --query "LoadBalancers[0].DNSName" --output text
$tg     = aws elbv2 describe-target-groups --names foodzone-tg --query "TargetGroups[0].TargetGroupArn" --output text
$sgAlb  = aws ec2 describe-security-groups --filters "Name=group-name,Values=foodzone-alb-sg" --query "SecurityGroups[0].GroupId" --output text
$lt     = aws ec2 describe-launch-templates --launch-template-names foodzone-lt --query "LaunchTemplates[0].LaunchTemplateId" --output text
"alb=$alb"; "albDns=$albDns"; "tg=$tg"; "sgAlb=$sgAlb"; "lt=$lt"
