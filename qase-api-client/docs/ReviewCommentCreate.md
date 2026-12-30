# ReviewCommentCreate


## Properties

Name | Type | Description | Notes
------------ | ------------- | ------------- | -------------
**content** | **str** | Comment text in Markdown. | 
**attachments** | **List[str]** | Hashes of files uploaded earlier to the same project with the attachment API (see &#x60;POST /attachment/{code}&#x60;). | [optional] 

## Example

```python
from qase.api_client_v1.models.review_comment_create import ReviewCommentCreate

# TODO update the JSON string below
json = "{}"
# create an instance of ReviewCommentCreate from a JSON string
review_comment_create_instance = ReviewCommentCreate.from_json(json)
# print the JSON string representation of the object
print(ReviewCommentCreate.to_json())

# convert the object into a dict
review_comment_create_dict = review_comment_create_instance.to_dict()
# create an instance of ReviewCommentCreate from a dict
review_comment_create_from_dict = ReviewCommentCreate.from_dict(review_comment_create_dict)
```
[[Back to Model list]](../README.md#documentation-for-models) [[Back to API list]](../README.md#documentation-for-api-endpoints) [[Back to README]](../README.md)


